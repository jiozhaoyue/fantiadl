import time
import sqlite3
import os
import sys
import threading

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


class FantiaDlDatabase:
    def __init__(self, db_path):
        self.conn = None
        self.cursor = None
        self.mirror = None          # second FantiaDlDatabase or None (global ledger)
        self._mirror_failed = False
        self._lock = threading.RLock()
        if db_path is None:
            return

        db_dir = os.path.dirname(os.path.abspath(db_path))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)

        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()

        try:
            self.cursor.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            pass

        self.cursor.execute("CREATE TABLE IF NOT EXISTS urls (url TEXT PRIMARY KEY, timestamp INTEGER)")

        # Migrate legacy databases: add skip_paid_content column if the posts
        # table predates it. Fresh databases get the column via CREATE TABLE below.
        self.cursor.execute("CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY, title TEXT, fanclub INTEGER, posted_at INTEGER, converted_at INTEGER, download_complete INTEGER, timestamp INTEGER, skip_paid_content INTEGER DEFAULT 1)")
        columns = {row["name"] for row in self.cursor.execute("PRAGMA table_info(posts)").fetchall()}
        if "skip_paid_content" not in columns:
            self.cursor.execute("ALTER TABLE posts ADD COLUMN skip_paid_content INTEGER DEFAULT 1")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS post_contents (id INTEGER PRIMARY KEY, parent_post INTEGER, title TEXT, category TEXT, price INTEGER, currency TEXT, timestamp INTEGER, FOREIGN KEY(parent_post) REFERENCES posts(id))")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS crawl_states (crawl_key TEXT PRIMARY KEY, fanclub TEXT, next_page INTEGER, completed INTEGER, timestamp INTEGER)")
        self.cursor.execute("CREATE TABLE IF NOT EXISTS crawl_post_metadata (crawl_key TEXT, post_id TEXT, page_number INTEGER, post_index INTEGER, posted_at TEXT, converted_at TEXT, matched_month INTEGER, error TEXT, timestamp INTEGER, PRIMARY KEY(crawl_key, post_id))")

        self.conn.commit()

    def __del__(self):
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass

    def close(self):
        """Close the primary connection and any attached ledger mirror."""
        with self._lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None
            if self.mirror is not None:
                self.mirror.close()
                self.mirror = None

    # Helper methods

    def execute(self, query, args):
        wrote = False
        with self._lock:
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

    def fetchone(self, query, args):
        with self._lock:
            if self.conn is None:
                return None
            self.cursor.execute(query, args)
            return self.cursor.fetchone()

    # INSERT, REPLACE

    def insert_post(self, id, title, fanclub, posted_at, converted_at, skip_paid_content=1):
        self.execute(
            "REPLACE INTO posts (id, title, fanclub, posted_at, converted_at, download_complete, timestamp, skip_paid_content) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (id, title, fanclub, posted_at, converted_at, int(time.time()), skip_paid_content),
        )

    def insert_post_content(self, id, parent_post, title, category, price, price_unit):
        self.execute(
            "INSERT OR REPLACE INTO post_contents VALUES (?, ?, ?, ?, ?, ?, ?)",
            (id, parent_post, title, category, price, price_unit, int(time.time())),
        )

    def insert_url(self, url):
        self.execute("INSERT OR IGNORE INTO urls VALUES (?, ?)", (url, int(time.time())))

    def insert_crawl_post_metadata(self, crawl_key, post_id, page_number, post_index, posted_at, converted_at, matched_month, error=None):
        self.execute(
            "REPLACE INTO crawl_post_metadata (crawl_key, post_id, page_number, post_index, posted_at, converted_at, matched_month, error, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (crawl_key, str(post_id), page_number, post_index, posted_at, converted_at, int(matched_month), error, int(time.time())),
        )

    # SELECT

    def find_post(self, id):
        return self.fetchone("SELECT * FROM posts WHERE id = ?", (id,))

    def is_post_content_downloaded(self, id):
        return self.fetchone("SELECT timestamp FROM post_contents WHERE id = ?", (id,)) is not None

    def is_url_downloaded(self, url):
        return self.fetchone("SELECT timestamp FROM urls WHERE url = ?", (url,)) is not None

    def find_crawl_state(self, crawl_key):
        return self.fetchone("SELECT * FROM crawl_states WHERE crawl_key = ?", (crawl_key,))

    def find_crawl_post_metadata(self, crawl_key, post_id):
        return self.fetchone("SELECT * FROM crawl_post_metadata WHERE crawl_key = ? AND post_id = ?", (crawl_key, str(post_id)))

    def get_crawl_matched_post_ids(self, crawl_key):
        with self._lock:
            if self.conn is None:
                return []
            self.cursor.execute(
                "SELECT post_id FROM crawl_post_metadata WHERE crawl_key = ? AND matched_month = 1 AND error IS NULL ORDER BY page_number, post_index",
                (crawl_key,),
            )
            return [row["post_id"] for row in self.cursor.fetchall()]

    # REPORT

    def get_report_stats(self):
        """Aggregate download stats from the posts table for the rate report."""
        with self._lock:
            if self.conn is None:
                return None
            self.cursor.execute(
                "SELECT COUNT(*) AS total_posts, "
                "COALESCE(SUM(CASE WHEN download_complete = 1 THEN 1 ELSE 0 END), 0) AS completed_posts, "
                "COALESCE(SUM(CASE WHEN download_complete = 0 THEN 1 ELSE 0 END), 0) AS incomplete_posts, "
                "MIN(posted_at) AS earliest_posted, MAX(posted_at) AS latest_posted, "
                "MAX(timestamp) AS last_updated "
                "FROM posts"
            )
            overall = dict(self.cursor.fetchone())

            self.cursor.execute(
                "SELECT fanclub, COUNT(*) AS total_posts, "
                "COALESCE(SUM(CASE WHEN download_complete = 1 THEN 1 ELSE 0 END), 0) AS completed_posts, "
                "COALESCE(SUM(CASE WHEN download_complete = 0 THEN 1 ELSE 0 END), 0) AS incomplete_posts, "
                "MIN(posted_at) AS earliest_posted, MAX(posted_at) AS latest_posted "
                "FROM posts GROUP BY fanclub ORDER BY total_posts DESC"
            )
            per_fanclub = [dict(row) for row in self.cursor.fetchall()]

            self.cursor.execute("SELECT COUNT(*) AS total_contents FROM post_contents")
            overall["total_contents"] = dict(self.cursor.fetchone())["total_contents"]

            self.cursor.execute("SELECT COUNT(*) AS total_urls FROM urls")
            overall["total_urls"] = dict(self.cursor.fetchone())["total_urls"]

            return {"overall": overall, "per_fanclub": per_fanclub}

    # UPDATE

    def update_post_download_complete(self, id, download_complete=1, skip_paid_content=1):
        self.execute(
            "UPDATE posts SET download_complete = ?, timestamp = ?, skip_paid_content = ? WHERE id = ?",
            (download_complete, int(time.time()), skip_paid_content, id),
        )

    def update_post_converted_at(self, id, converted_at):
        self.execute(
            "UPDATE posts SET converted_at = ?, timestamp = ? WHERE id = ?",
            (converted_at, int(time.time()), id),
        )

    def update_crawl_state(self, crawl_key, fanclub, next_page, completed=0):
        self.execute(
            "REPLACE INTO crawl_states (crawl_key, fanclub, next_page, completed, timestamp) VALUES (?, ?, ?, ?, ?)",
            (crawl_key, str(fanclub), int(next_page), int(completed), int(time.time())),
        )
