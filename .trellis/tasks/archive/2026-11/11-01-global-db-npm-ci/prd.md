# Global download ledger DB + npm publish CI

## Goal

1. Every download is recorded into a machine-wide ("global") SQLite ledger by default — whether or not `--db` is given — so the whole computer's download history is always on record.
2. The release workflow publishes the npm package automatically on version tags, closing the "npm registry 未发包" gap found in the 2026-11-01 status check.

## Background (status check 2026-11-01)

- GitHub Releases: OK (v2.1.0, 3 platform binaries + SHA256SUMS).
- npm registry: `fantiadl` NOT published (404). `npm i -g github:jiozhaoyue/fantiadl` works.
- PyPI: name `fantiadl` is taken by upstream author (bitto). Out of scope — user chose "npm CI only".
- Current DB feature: opt-in `--db PATH` (SQLite). No DB at all when unspecified.

## Requirements

### R1 — Global ledger (dual-write semantics, agreed with user)

- A machine-wide SQLite ledger records every download, always on by default.
- `--db PATH` still works and keeps its current meaning: skip/resume judgment reads the `--db` file only.
- When `--db` is NOT given, behavior is unchanged (no skip/resume judgment, exactly as today) — the global ledger only adds recording, it must not change what gets downloaded.
- `--rate-report` without `--db` now reads the global ledger (with `--db`, unchanged).
- Opt-out flag `--no-global-db` restores the pre-feature behavior entirely (no ledger created, no writes).
- Global ledger location (platform standard, auto-created):
  - Windows: `%LOCALAPPDATA%\fantiadl\fantiadl.db`
  - macOS: `~/Library/Application Support/fantiadl/fantiadl.db`
  - Linux: `${XDG_DATA_HOME:-~/.local/share}/fantiadl/fantiadl.db`
- Env override `FANTIADL_GLOBAL_DB` replaces the default path.
- Ledger write failures must never crash or slow down downloads (warn once, continue).
- If `--db` resolves to the same file as the global ledger, use a single connection (no double write).

### R2 — npm publish CI

- `release.yml` gains a `publish-npm` job that runs on `v*` tag pushes (same trigger as binary release).
- Job fails fast if `package.json` version ≠ `fantiadl/__version__.py` version (sync guard).
- Publishing uses `NPM_TOKEN` repo secret (`NODE_AUTH_TOKEN`); job must degrade to a clear failure message when the secret is absent, not silently skip.
- README (EN + CN) documents that npm registry publishing is automated on tags and that `NPM_TOKEN` must be configured once.

### Out of scope

- PyPI publishing (name occupied by upstream).
- Changing skip/resume semantics when `--db` is absent (a ledger-only read side is a possible future task).

## Acceptance Criteria

- [x] AC1: Run with no `--db` → platform global ledger file is created and receives `urls` / `posts` / `post_contents` rows; download behavior identical to pre-feature run (verified by tests, not manual long downloads).
- [x] AC2: Run with `--db X` → rows land in both `X` and the global ledger; skip logic (`is_url_downloaded`, `find_post`, bypass checks) reads `X` only.
- [x] AC3: `--no-global-db` → global ledger file is never created nor written; with no `--db` this equals legacy behavior (zero DB files).
- [x] AC4: `--db` pointing at the same absolute path as the global ledger → exactly one connection, single write.
- [x] AC5: `--rate-report` without `--db` reads the global ledger; with `--db` reads that file; if neither database file exists → clear error message, no crash.
- [x] AC6: `FANTIADL_GLOBAL_DB` overrides the ledger path (unit tested).
- [x] AC7: Ledger path resolves correctly for Windows / macOS / Linux (unit tested by patching `os.name` / env).
- [x] AC8: Mirror-write failure is caught, warned once, download continues (unit tested).
- [x] AC9: `release.yml` has `publish-npm` job gated on `v*` tags with the version-sync guard; documented NPM_TOKEN setup.
- [x] AC10: README.md and README_CN.md document the global ledger, `--no-global-db`, `FANTIADL_GLOBAL_DB`, and npm publish automation.
- [x] AC11: All existing tests still pass; new tests cover dual-write, path resolution, opt-out, same-path guard.
