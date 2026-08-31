# Database Guidelines

> Database patterns and conventions for this project.

---

## Overview

- **Direct `sqlite3`, no ORM.** `FantiaDlDatabase` in `fantiadl/db.py`.
- The database is **optional**: `db_path=None` → `self.conn` stays `None` and
  every method silently no-ops (guarded by `if self.conn is None: return`).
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

## Common Mistakes

<!-- Database-related mistakes your team has made -->

(To be filled by the team)
