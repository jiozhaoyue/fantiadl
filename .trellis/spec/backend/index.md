# Backend Development Guidelines

> Best practices for backend development in this project.

---

## Overview

Fantiadl is a **Python CLI downloader** for Fantia fanclubs/posts. There is no
web backend — "backend" here means the core downloader engine
(`fantiadl/models.py`), the SQLite state store (`fantiadl/db.py`), the CLI
orchestrator (`fantiadl/fantiadl.py`), and the interactive prompt helper
(`fantiadl/prompt.py`). Distribution is dual-channel: **PyPI (setuptools) +
npm wrapper** (`bin/fantiadl.js` spawns `python -m fantiadl`).

---

## Guidelines Index

| Guide | Description | Status |
|-------|-------------|--------|
| [Directory Structure](./directory-structure.md) | Module organization and file layout | Filled |
| [Database Guidelines](./database-guidelines.md) | sqlite3 patterns, migrations | Filled |
| [Error Handling](./error-handling.md) | Error types, handling strategies | Filled |
| [Quality Guidelines](./quality-guidelines.md) | Code standards, forbidden patterns | Filled |
| [Logging Guidelines](./logging-guidelines.md) | Console output, log levels | Filled |

---

## Pre-Development Checklist

Before writing code in the `fantiadl/` package, confirm:

1. **A new CLI flag?** It must appear in `fantiadl/fantiadl.py` argparse, be
   threaded into `FantiaDownloader.__init__` (same snake_case `dest`), and be
   documented in **both** `README.md` and `README_CN.md` (identical structure,
   language-only differences).
2. **A new config key?** Add it to `config.json.example` with a sensible
   default; `load_config()` picks it up automatically via `setattr`.
3. **New output line?** Use `self.output(..., level="detail"|"summary")` — never
   bare `print` inside the downloader (exceptions: `generate_report()` and
   fatal errors in `fantiadl.py`).
4. **DB schema change?** Follow the `PRAGMA table_info` migration pattern in
   `db.py` (see database-guidelines.md).
5. **Tests**: at minimum extend `tests/test_month_filter.py` style — hand-rolled
   fakes + `unittest`, no network calls.

## Quality Check (post-implementation)

- `python -m unittest discover tests -v` passes (CI runs this on 3.8/3.10/3.12).
- `python -m compileall -q fantiadl tests` clean.
- `python -m fantiadl --help` shows the new flag in the right group.
- Bilingual READMEs updated in the same commit.
- `--rate-report` / `--dir-template` / `--per-post-output` behavior verified
  (rate-report must work standalone: `python -m fantiadl --rate-report --db x.db`).
- New CLI flag with a real run when touching download paths:
  `python -m fantiadl -n 1 --output-directory .test_download --config config.json --non-interactive`
  (unit tests bypass `__init__` and miss None-coercion bugs).
- Version bump touches BOTH `__version__.py` and `package.json` (CI enforces
  equality). Before npm publish: `npm pack --dry-run` shows no `__pycache__`
  and includes `requirements.txt`.

---

**Language**: All documentation should be written in **English**.
