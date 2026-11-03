# Implement — Global download ledger DB + npm publish CI

Ordered checklist. Validation commands after each step; full-scope check at the end.

## Step 1 — `fantiadl/db.py`: path helper + mirror plumbing

- [ ] Add `import sys` if missing; add `GLOBAL_DB_ENV = "FANTIADL_GLOBAL_DB"` constant.
- [ ] Add `get_global_db_path()` per design §1.1 (Windows / macOS / Linux + env override).
- [ ] `FantiaDlDatabase.__init__`: add `self.mirror = None`, `self._mirror_failed = False` (init **before** any early `return` when `db_path is None` — a ledger-only instance is constructed with `None`).
- [ ] Rewrite `execute()` per design §1.2: primary write → mirror write (guarded, warn-once, detach on failure). Keep DDL in `__init__` on `self.cursor` (bypasses mirror).
- [ ] Sanity: `python -c "from fantiadl.db import get_global_db_path; print(get_global_db_path())"` on this Windows machine → expect `%LOCALAPPDATA%\fantiadl\fantiadl.db`.

## Step 2 — `fantiadl/fantiadl.py`: CLI + resolution

- [ ] Import `get_global_db_path`, `FantiaDlDatabase` (both import styles of the existing shim).
- [ ] Add `--no-global-db` argument (design §1.3 help text).
- [ ] Add `resolve_db_targets(opts)` helper.
- [ ] Download path: after `load_config`/env fallbacks, call `resolve_db_targets`; construct `FantiaDownloader(..., db_path=primary, db_mirror=ledger)` (add the kwarg to the existing call).
- [ ] `--rate-report` branch: replace the "requires --db" `sys.exit`; primary = `--db` or global path; if file missing → `sys.exit` with clear message; report reads that single connection (no mirror attach needed).
- [ ] Update `--rate-report` and `--db` help strings to mention the ledger.

## Step 3 — `fantiadl/models.py`: constructor kwarg

- [ ] `FantiaDownloader.__init__(..., db_mirror=None)`; after `self.db = FantiaDlDatabase(db_path)`: `if db_mirror is not None: self.db.mirror = db_mirror`.
- [ ] No other changes in models.py — read guards stay primary-only by construction.

## Step 4 — `tests/test_db.py`: new tests

- [ ] Six tests per design §4 (path platforms, env override, dual-write, ledger-only, opt-out/no-file, same-path guard, mirror failure degrade).
- [ ] Follow existing test style in `tests/test_utils.py` (stdlib unittest, tempdirs via `tempfile.TemporaryDirectory`).
- [ ] Run: `python -m unittest discover -s tests -v`.

## Step 5 — npm publish CI

- [ ] `.github/workflows/release.yml`: add `publish-npm` job per design §2 (checkout → setup-node 20 + registry-url → version guard → NPM_TOKEN presence check → `npm publish` with `NODE_AUTH_TOKEN`).
- [ ] Local validation: `node -p "require('./package.json').version"` runs; YAML parses (`python -c "import yaml,io;yaml.safe_load(io.open('.github/workflows/release.yml',encoding='utf-8'))"` — PyYAML availability permitting; else careful review).

## Step 6 — Docs

- [ ] `README.md`: under Install/npm section note "published automatically on `v*` tags via CI (requires `NPM_TOKEN` secret once)"; add "Download ledger" subsection under Usage/Config: default location table, `--no-global-db`, `FANTIADL_GLOBAL_DB`, `--rate-report` now works without `--db`.
- [ ] `README_CN.md`: mirror the same in Chinese.

## Step 7 — Full-scope check (final 2.2)

- [ ] `python -m unittest discover -s tests -v` green.
- [ ] Smoke: `python fantiadl.py --help` shows `--no-global-db`; `python fantiadl.py --rate-report` (no prior runs, fresh `FANTIADL_GLOBAL_DB` temp path) → clear error, no traceback.
- [ ] `python -m pyflakes fantiadl/ tests/` or `python -m py_compile` on touched files (pyflakes if available).
- [ ] Cross-check AC1–AC11 in `prd.md`; tick boxes.
- [ ] Review diff for spec compliance (`.trellis/spec/backend/*`).

## Rollback points

- After Step 3: feature complete in code, CI untouched — safe stopping point.
- Steps 5/6 are additive and independently revertible.
