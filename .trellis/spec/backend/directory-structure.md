# Directory Structure

> How backend code is organized in this project.

---

## Overview

Single-package Python project. All logic lives in `fantiadl/`; the repo root
holds packaging (setup.py, requirements.txt, package.json), config
(`config.json.example`), a root `fantiadl.py` shim, and `tests/`.

---

## Directory Layout

```
fantiadl/
├── __init__.py          # package marker (imports .fantiadl)
├── __main__.py          # enables `python -m fantiadl` → cli()
├── __version__.py       # single source of truth: __version__ = "x.y.z"
├── fantiadl.py          # CLI: argparse definitions + main() orchestration
├── models.py            # core engine: FantiaDownloader / FantiaClub (~1000 lines)
├── db.py                # FantiaDlDatabase: thin sqlite3 wrapper
└── prompt.py            # interactive ask() + global non-interactive switch
bin/fantiadl.js          # npm wrapper: spawnSync python -m fantiadl
scripts/postinstall.js   # npm install → pip install requirements.txt
fantiadl.py              # root shim: from fantiadl.fantiadl import cli; cli()
tests/                   # unittest-based tests (hand-rolled fakes, no network)
```

---

## Module Organization

- **CLI layer** (`fantiadl.py`): argparse only — argument groups, `load_config`,
  env fallbacks, calling into `FantiaDownloader`. No business logic.
- **Engine layer** (`models.py`): `FantiaDownloader` holds session, delays,
  retries, and all `download_*`/`fetch_*` methods.
- **Persistence** (`db.py`): `FantiaDlDatabase` wraps sqlite3; every method maps
  to one SQL operation. Never put HTTP or download logic here.
- **Interaction** (`prompt.py`): module-global `_non_interactive` switch via
  `set_non_interactive()` / `is_non_interactive()`.
- **New features** go into the existing files — do not create new modules for
  single functions; extract only when a file exceeds ~1200 lines or a concern
  (e.g. crawljob building) grows beyond one module.

---

## Versioning

- `fantiadl/__version__.py` is the single source of truth.
- `setup.py` reads it via `exec(open(...).read())`.
- `package.json` version must be kept **in sync manually** — it is currently
  the most common drift point (see quality-guidelines.md).


## Naming Conventions

<!-- File and folder naming rules -->

(To be filled by the team)

---

## Examples

<!-- Link to well-organized modules as examples -->

(To be filled by the team)
