# Design — Global download ledger DB + npm publish CI

## 1. Global ledger

### 1.1 Path resolution — `fantiadl/db.py`

New module-level helper:

```python
GLOBAL_DB_ENV = "FANTIADL_GLOBAL_DB"

def get_global_db_path():
    """Machine-wide ledger location. FANTIADL_GLOBAL_DB overrides the default."""
    env = os.environ.get(GLOBAL_DB_ENV)
    if env:
        return os.path.abspath(os.path.expanduser(env))
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return os.path.join(base, "fantiadl", "fantiadl.db")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/fantiadl/fantiadl.db")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "fantiadl", "fantiadl.db")
```

Notes:
- `sys` already imported in `db.py`? No — add `import sys`.
- Windows fallback to `~\AppData\Local` covers exotic environments without `LOCALAPPDATA`.
- `os.makedirs(db_dir, exist_ok=True)` already happens in `FantiaDlDatabase.__init__`, so first use creates the directory tree.

### 1.2 Dual-write inside `FantiaDlDatabase`

The class funnels **all writes** through `execute()` (INSERT/REPLACE/UPDATE helpers all call it) and **all reads** through `fetchone()` / direct `self.cursor` reads. That gives a single choke point:

```python
def __init__(self, db_path):
    ...
    self.mirror = None          # second FantiaDlDatabase or None
    self._mirror_failed = False
    ...

def execute(self, query, args):
    wrote = False
    if self.conn is not None:
        self.cursor.execute(query, args)
        self.conn.commit()
        wrote = True
    if self.mirror is not None:
        try:
            self.mirror.execute(query, args)   # mirror has its own conn/commit
        except sqlite3.Error:
            # ledger is best-effort: never break downloads; warn once
            if not self._mirror_failed:
                sys.stderr.write("Warning: global ledger write failed; continuing without it.\n")
                self._mirror_failed = True
            self.mirror = None                 # stop retrying this session
    return wrote
```

- Reads never touch the mirror → skip/resume judgment semantics are untouched (AC2).
- `REPLACE INTO` / `INSERT OR IGNORE` writes are idempotent, so replaying the same statement on both files is safe.
- Mirror-out rule after first failure keeps the hot path clean (one warning, then no overhead).
- Recursion safety: `mirror.execute` has `mirror.mirror = None` (never set on mirror instances), so no infinite recursion.
- `__init__`'s schema DDL uses `self.cursor.execute` directly and bypasses `execute()` — correct: DDL must not replay on the mirror (the mirror creates its own schema in its own `__init__`).

### 1.3 Wiring — `fantiadl/fantiadl.py` + `models.py`

CLI additions:

```python
cmdl_parser.add_argument("--no-global-db", action="store_true", dest="no_global_db",
                         help="disable the machine-wide download ledger (default: every run is recorded)")
```

Resolution logic in `main()` (single helper, used by both download and `--rate-report` paths):

```python
def resolve_db_targets(opts):
    """Returns (primary_path, ledger_db_or_None)."""
    primary = opts.db_path or None
    ledger = None
    if not opts.no_global_db:
        global_path = get_global_db_path()
        if primary and os.path.abspath(primary) == os.path.abspath(global_path):
            pass                      # same file: single connection, no mirror (AC4)
        else:
            ledger = FantiaDlDatabase(global_path)
    return primary, ledger
```

`FantiaDownloader.__init__` gains one optional kwarg:

```python
def __init__(self, ..., db_mirror=None):
    ...
    self.db = FantiaDlDatabase(db_path)
    if db_mirror is not None:
        self.db.mirror = db_mirror
```

- `--db` given → `db_path=X`, `db_mirror=ledger` → `X` judges, both record (AC2).
- No `--db` → `db_path=None`, `db_mirror=ledger` → `self.db.conn` stays `None` so every read guard (`if self.db.conn and ...`) behaves exactly as before; writes still flow to the ledger via `execute()` (AC1, AC3-inverse).
- `--no-global-db` + no `--db` → `db_path=None`, `db_mirror=None` → zero DB files (AC3, legacy behavior).
- The `--rate-report` branch replaces its `sys.exit` guard: primary = `--db` if given else global path; if the chosen file doesn't exist → `sys.exit("Error: ...no database found; run a download first...")`.

### 1.4 Deliberate non-goals

- No migration/backfill from existing `--db` files into the ledger (user can point `FANTIADL_GLOBAL_DB` at an old file if they want it as the ledger).
- No schema changes to existing tables — the ledger reuses the identical schema, so a ledger file can later be passed as `--db` and still work.

## 2. npm publish CI — `.github/workflows/release.yml`

New job, same tag gate as `publish-release`:

```yaml
  publish-npm:
    name: Publish npm package
    needs: build-binaries          # binaries validated first; npm package itself is source-only
    if: startsWith(github.ref, 'refs/tags/v')
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
          registry-url: "https://registry.npmjs.org"
      - name: Guard: package.json version == fantiadl/__version__.py
        run: |
          PKG=$(node -p "require('./package.json').version")
          PY=$(python -c "...parse __version__.py...")
          [ "$PKG" = "$PY" ] || { echo "::error::version mismatch: package.json=$PKG __version__.py=$PY"; exit 1; }
      - name: Check NPM_TOKEN configured
        env: { NPM_TOKEN: "${{ secrets.NPM_TOKEN }}" }
        run: |
          if [ -z "$NPM_TOKEN" ]; then
            echo "::error::NPM_TOKEN secret is not set. Add it in repo Settings > Secrets > Actions (an npm automation token)."; exit 1
          fi
      - run: npm publish
        env:
          NODE_AUTH_TOKEN: ${{ secrets.NPM_TOKEN }}
```

- `needs: build-binaries` keeps ordering ("publish only after the binaries of the same tag built") without coupling artifacts.
- Explicit missing-secret check satisfies the "clear failure, not silent skip" requirement.
- No `--access public` needed (unscoped package); no provenance flag for now.

## 3. Compatibility / rollout

- Pure additive: new optional kwarg, new flag, new helper. Existing `--db` users see zero change except rows also landing in the ledger.
- Fresh environments: first run creates `%LOCALAPPDATA%\fantiadl\` (or equivalent) — acceptable, matches tool conventions; `--no-global-db` available for portable/locked-down setups.
- Rollback: remove the flag wiring or ship `--no-global-db`; ledger file can simply be deleted.

## 4. Test plan (maps to ACs)

`tests/test_db.py` (new, stdlib `unittest` to match existing tests):
1. `test_global_path_platforms` — patch `os.name`/`sys.platform`/env → expected paths (AC7), incl. `FANTIADL_GLOBAL_DB` override (AC6) and `LOCALAPPDATA` fallback.
2. `test_dual_write` — primary `--db` + ledger: `insert_post`/`insert_url` land in both; `fetchone` reads primary only (AC1, AC2).
3. `test_ledger_only_when_no_db` — `FantiaDlDatabase(None)` + mirror attached: reads all falsy (legacy behavior), writes reach mirror (AC1).
4. `test_no_global_db` — no mirror, no primary → no file created anywhere (AC3).
5. `test_same_path_single_connection` — `resolve_db_targets` with `--db == global path` returns no mirror (AC4).
6. `test_mirror_failure_degrades` — mirror backed by a corrupt/readonly path → `execute()` warns once, primary still written, mirror detached (AC8).

`resolve_db_targets` lives in `fantiadl.py`; import via the existing package path (`from fantiadl.fantiadl import resolve_db_targets` — note `fantiadl.py`'s try/except import shim works both as module and script).
