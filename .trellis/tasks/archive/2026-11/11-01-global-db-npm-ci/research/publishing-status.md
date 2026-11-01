# Publishing status check — 2026-11-01

Findings from live registry queries (curl) and repo inspection.

## npm registry

- `GET https://registry.npmjs.org/fantiadl` → `{"error":"Not found"}` — **package name is free**.
- Repo has full npm wrapper ready: `package.json` (v2.1.0, `bin/fantiadl.js`, `scripts/postinstall.js`, `files` whitelist). Never published.
- README already documents `npm i -g github:jiozhaoyue/fantiadl` (works without registry).

## PyPI

- `GET https://pypi.org/pypi/fantiadl/json` → exists, **owned by upstream author "bitto"**, only release 2.0.4.
- This fork cannot publish under `fantiadl`; would need a new name. User decision (2026-11-01): skip PyPI, npm CI only.

## GitHub Releases

- `GET api.github.com/repos/jiozhaoyue/fantiadl/releases` → `v2.1.0` published 2026-10-12, 4 assets
  (`fantiadl-windows-x86_64.exe`, `fantiadl-linux-x86_64`, `fantiadl-macos-arm64`, `SHA256SUMS.txt`).
- `release.yml` builds PyInstaller binaries on `v*` tags; **no npm/PyPI publish jobs**.

## Version sync

- `package.json` version: 2.1.0
- `fantiadl/__version__.py`: 2.1.0 — currently in sync; guard still needed to prevent drift.

## npm publish job implications

- `NPM_TOKEN` secret (npm "Automation" type token) must be added once by the repo owner:
  Settings → Secrets and variables → Actions.
- First `npm publish` claims the free name; subsequent publishes require the version in
  `package.json` to be bumped (npm rejects republishing the same version) — hence the
  version-sync guard in the job.
