# Quality Guidelines

> Code quality standards for backend development.

---

## Overview

Python CLI tool; keep it dependency-light (requests, beautifulsoup4 only) and
Windows-friendly (primary dev shell is PowerShell; npm wrapper uses
`shell: true` on Windows). Style is pragmatic — no type annotations anywhere,
single quotes, 4-space indent, snake_case.

---

## Forbidden Patterns

- **Bare `print` inside `models.py`** — use `self.output()`; exceptions:
  `generate_report()` only.
- **f-string SQL values** — always `?` placeholders.
- **`except Exception: pass` without logging** — batch loops must print
  `traceback.print_exc()`.
- **New email/password/netrc login paths** — deprecated; session cookie only.
- **Adding CLI args without updating both READMEs** — EN/CN structure must
  stay identical, language-only differences.
- **Config keys without defaults in `config.json.example`** — `load_config`
  blindly `setattr`s every key; missing keys silently rely on argparse defaults.
- **Version drift between `__version__.py` and `package.json`** — keep in sync
  in the same commit.
- **`getattr(cmdl_opts, x, default)` with hardcoded defaults in the
  `FantiaDownloader(...)` call** — prefer threading from a single place; at
  minimum keep defaults identical to the argparse ones.

---

## Required Patterns

- Constructor takes all tunables as kwargs with defaults, defensively coerced:
  `max(0, int(x))`, `max(0.0, float(x))`, `bool(x)`, `x or ""`.
- Side effects (session init, login) happen in `__init__`, skippable via
  `skip_login=True` (used by `--rate-report`).
- `_render_dir_template` / `sanitize_for_path` on any user-influenced path
  segment; slashes inside token values sanitized so templates can't escape
  the output root.
- Module-level compiled regexes and URL constants (`XXX_API`).
- Public methods get at least a one-line docstring.
- Keep 429 handling out of urllib3 Retry — handle at app level.
- **CLI flag defaults must match `FantiaDownloader.__init__` defaults.**
  `--skip-paid-content` uses `action="store_true", default=True` so the
  downloader never receives `None` for a bool it later coerces with `int()`.
  Any store_true flag whose value flows into `int()`/`bool()` logic needs a
  real default, not `None`.
- **`load_config` precedence is CLI > config.json > defaults.** Implementation
  compares current value against `cmdl_parser.get_default(dest)`; keys not on
  the parser (e.g. `cookie` alias for `session_arg`) are always applied.
  Never regress to unconditional `setattr` — it breaks CLI-over-config.
- **npm packaging**: `package.json` `files` must include `requirements.txt`
  (postinstall reads it), and must exclude bytecode via
  `!**/__pycache__/**` + `!**/*.py[cod]` (root `.npmignore` does NOT apply
  inside a `files` whitelist). Verify with `npm pack --dry-run` before
  publishing.

---

## Testing Requirements

- **`unittest`** (not pytest). Run: `python -m unittest tests.test_month_filter -v`.
- Hand-rolled fakes (`FakeResponse`, `FakeCrawlDb`) instead of mock libraries.
- Network isolation: construct downloader via
  `FantiaDownloader.__new__(FantiaDownloader)` + manual attribute injection +
  monkeypatched `_robust_request` / `fetch_post_metadata` — never call real
  `__init__` (it logs in).
- Test naming: `class XxxTests`, `test_behavior_condition`.
- Assertions via `assertEqual` etc., not bare `assert`.

---

## Code Review Checklist

- [ ] Output goes through `self.output()` with correct level.
- [ ] New flag documented in both READMEs + `--help` group placement.
- [ ] Config example updated if a config key is involved.
- [ ] DB change follows PRAGMA migration pattern + `COALESCE` on aggregates.
- [ ] `continue_on_error` / `KeyboardInterrupt` handled in new loops.
- [ ] No cookie/secret logging.
- [ ] Version bumped in `__version__.py` **and** `package.json` together.


(To be filled by the team)
