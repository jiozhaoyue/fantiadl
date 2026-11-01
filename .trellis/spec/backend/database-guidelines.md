# Database Guidelines

> Database patterns and conventions for this project.

---

## Overview

- **Direct `sqlite3`, no ORM.** `FantiaDlDatabase` in `fantiadl/db.py`.
- The database is **optional**: `db_path=None` → `self.conn` stays `None` and
  every method silently no-ops (guarded by `if self.conn is None: return`).
- A **machine-wide ledger** (`get_global_db_path()`, opt-out `--no-global-db`)
  is attached as `self.mirror` and records every write; see the dual-write
  section below.
- `row_factory = sqlite3.Row` so results are accessible by column name.
- All timestamps are `int(time.time())` Unix epoch.
- All queries use `?` placeholders — never f-strings for values.

---

## Query Patterns

- **One method per SQL operation**, grouped by comment sections:
  `# INSERT, REPLACE` / `# SELECT` / `# REPORT` / `# UPDATE`.
- Idempotent writes: `INSERT OR IGNORE` (urls), `REPLACE INTO` (posts,
  crawl states) so re-runs don't fail.
- `execute(query, args)` commits after every statement; `fetchone` returns a
  `Row` (or `None`).

```python
def insert_post(self, id, title, fanclub, posted_at, converted_at, skip_paid_content=1):
    self.execute("REPLACE INTO posts (id, title, fanclub, posted_at, converted_at, download_complete, timestamp, skip_paid_content) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
                 (id, title, fanclub, posted_at, converted_at, int(time.time()), skip_paid_content))
```

---

## Migrations

- Pattern: `CREATE TABLE IF NOT EXISTS` (fresh DBs get the full schema),
  then `PRAGMA table_info` to detect a missing column on legacy DBs and
  `ALTER TABLE ... ADD COLUMN ...`.

```python
self.cursor.execute("CREATE TABLE IF NOT EXISTS posts (... skip_paid_content INTEGER DEFAULT 1)")
columns = {row["name"] for row in self.cursor.execute("PRAGMA table_info(posts)").fetchall()}
if "skip_paid_content" not in columns:
    self.cursor.execute("ALTER TABLE posts ADD COLUMN skip_paid_content INTEGER DEFAULT 1")
```

- Do **not** use try/except `OperationalError` as control flow for migration
  detection — `PRAGMA table_info` is the reliable way.
- Aggregates: wrap `SUM(...)` in `COALESCE(..., 0)` — SQLite returns `NULL`
  for SUM over an empty table, which crashes report formatting.

---

## Naming Conventions

- Tables: plural snake_case (`posts`, `post_contents`, `crawl_states`,
  `crawl_post_metadata`, `urls`).
- Columns: snake_case (`download_complete`, `skip_paid_content`, `parent_post`,
  `matched_month`).
- FKs use `parent_post` referencing `posts(id)` — declared in DDL only, no
  `PRAGMA foreign_keys` enforcement in practice.
- Methods: `insert_*` / `find_*` / `is_*_downloaded` / `update_*` /
  `get_*` prefixes matching the SQL semantics.


<!-- Table names, column names, index names -->

(To be filled by the team)

---

## Dual-Write Ledger (mirror)

- All writes funnel through `execute()`; all reads go through `fetchone()` or
  direct `self.cursor` reads. This asymmetry is the whole mechanism: attach a
  second `FantiaDlDatabase` as `self.mirror` and dual-write inside `execute()`
  only — **reads never touch the mirror**, so skip/resume judgment stays
  primary-only no matter what.
- Schema DDL in `__init__` runs on `self.cursor` directly and must NOT replay
  to the mirror — the mirror builds its own schema in its own `__init__`.
- Ledger writes are best-effort: catch `sqlite3.Error`, warn once, then detach
  (`self.mirror = None`) so the hot path never retries a broken ledger and
  downloads never crash on ledger failure.
- Writes replayed to the mirror must stay idempotent (`REPLACE INTO` /
  `INSERT OR IGNORE`) — both files receiving the same rows is expected.
- Same-file guard: when `--db` names the ledger file itself, attach no mirror.
  Compare with `os.path.normcase(os.path.abspath(...))` on both sides — plain
  `abspath` misses Windows case variants (`SAME.DB` vs `same.db`) and yields
  two connections to one file.
- Mirror instances never get their own mirror (recursion guard by construction).

---

## Common Mistakes

<!-- Database-related mistakes your team has made -->

- **Windows test file locks**: SQLite connections keep the file locked until
  closed; leaving them to GC breaks `TemporaryDirectory` cleanup with
  `WinError 32`. Close every conn (primary + mirror — `close()` cascades)
  before the tempdir context exits.
- **Same-path comparisons on Windows**: always `normcase` both sides; see the
  dual-write section.
