import io
import os
import tempfile
import unittest
from unittest import mock

from fantiadl import fantiadl as cli_mod
from fantiadl.db import FantiaDlDatabase, get_global_db_path, GLOBAL_DB_ENV


def close_all(*dbs):
    """Close sqlite connections eagerly so TemporaryDirectory cleanup works on Windows."""
    for db in dbs:
        if isinstance(db, FantiaDlDatabase):
            db.close()  # also closes any attached mirror; safe when already closed


class GetGlobalDbPathTests(unittest.TestCase):
    """get_global_db_path resolves per-platform defaults and env overrides."""

    def test_global_path_platforms(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            # Windows: %LOCALAPPDATA%\fantiadl\fantiadl.db
            with mock.patch("fantiadl.db.os.name", "nt"), \
                 mock.patch.dict(os.environ, {"LOCALAPPDATA": tmp_dir}):
                self.assertEqual(
                    os.path.join(tmp_dir, "fantiadl", "fantiadl.db"),
                    get_global_db_path(),
                )

            # Windows fallback when LOCALAPPDATA is unset
            with mock.patch("fantiadl.db.os.name", "nt"), \
                 mock.patch.dict(os.environ, {}):
                os.environ.pop("LOCALAPPDATA", None)
                expected = os.path.join(os.path.expanduser("~\\AppData\\Local"), "fantiadl", "fantiadl.db")
                self.assertEqual(expected, get_global_db_path())

            # macOS: ~/Library/Application Support/fantiadl/fantiadl.db
            with mock.patch("fantiadl.db.os.name", "posix"), \
                 mock.patch("fantiadl.db.sys.platform", "darwin"):
                expected = os.path.join(os.path.expanduser("~"), "Library", "Application Support", "fantiadl", "fantiadl.db")
                self.assertEqual(os.path.normpath(expected), os.path.normpath(get_global_db_path()))

            # Linux: ${XDG_DATA_HOME}/fantiadl/fantiadl.db
            with mock.patch("fantiadl.db.os.name", "posix"), \
                 mock.patch("fantiadl.db.sys.platform", "linux"), \
                 mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp_dir}):
                self.assertEqual(
                    os.path.join(tmp_dir, "fantiadl", "fantiadl.db"),
                    get_global_db_path(),
                )

            # Linux fallback when XDG_DATA_HOME is unset
            with mock.patch("fantiadl.db.os.name", "posix"), \
                 mock.patch("fantiadl.db.sys.platform", "linux"), \
                 mock.patch.dict(os.environ, {}):
                os.environ.pop("XDG_DATA_HOME", None)
                expected = os.path.join(os.path.expanduser("~/.local/share"), "fantiadl", "fantiadl.db")
                self.assertEqual(expected, get_global_db_path())

    def test_global_db_env_override(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            custom = os.path.join(tmp_dir, "custom", "ledger.db")
            with mock.patch.dict(os.environ, {GLOBAL_DB_ENV: custom}):
                self.assertEqual(os.path.abspath(custom), get_global_db_path())


class DualWriteTests(unittest.TestCase):
    """Writes land in both the primary --db and the ledger; reads stay primary-only."""

    def test_dual_write(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            primary = FantiaDlDatabase(os.path.join(tmp_dir, "primary.db"))
            ledger = FantiaDlDatabase(os.path.join(tmp_dir, "ledger.db"))
            primary.mirror = ledger

            primary.insert_post(1, "title", 10, 1700000000, 1700000001)
            primary.insert_url("https://fantia.jp/posts/1")

            self.assertIsNotNone(primary.find_post(1))
            self.assertIsNotNone(ledger.find_post(1))
            self.assertTrue(ledger.is_url_downloaded("https://fantia.jp/posts/1"))

            # A row that only exists in the ledger is invisible to primary reads
            ledger.insert_post(2, "ledger only", 10, 1, 2)
            self.assertIsNone(primary.find_post(2))

            close_all(primary, ledger)

    def test_ledger_only_when_no_db(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            ledger = FantiaDlDatabase(os.path.join(tmp_dir, "ledger.db"))
            db = FantiaDlDatabase(None)  # no primary --db
            db.mirror = ledger

            # Reads behave exactly as before (no DB connected)
            self.assertIsNone(db.find_post(1))
            self.assertFalse(db.is_url_downloaded("https://fantia.jp/posts/1"))
            self.assertFalse(db.is_post_content_downloaded(1))
            self.assertEqual([], db.get_crawl_matched_post_ids("key"))

            # Writes still reach the ledger
            db.insert_post(1, "title", 10, 1700000000, 1700000001)
            db.insert_url("https://fantia.jp/posts/1")
            self.assertIsNotNone(ledger.find_post(1))
            self.assertTrue(ledger.is_url_downloaded("https://fantia.jp/posts/1"))

            close_all(ledger)

    def test_no_global_db(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            # Library-level: no mirror, no primary -> execute() is a silent no-op
            db = FantiaDlDatabase(None)
            self.assertIsNone(db.mirror)
            db.insert_post(1, "title", 10, 1, 2)
            db.insert_url("https://fantia.jp/posts/1")
            self.assertEqual([], os.listdir(tmp_dir))

            # CLI-level: --no-global-db never creates the global ledger file
            global_path = os.path.join(tmp_dir, "global.db")
            opts = cli_mod.cmdl_parser.parse_args(["--no-global-db"])
            with mock.patch.dict(os.environ, {GLOBAL_DB_ENV: global_path}):
                primary, ledger = cli_mod.resolve_db_targets(opts)
            self.assertIsNone(primary)
            self.assertIsNone(ledger)
            self.assertEqual([], os.listdir(tmp_dir))

    def test_same_path_single_connection(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            same_path = os.path.join(tmp_dir, "global.db")

            # --db pointing at the ledger file: one connection, no mirror
            opts = cli_mod.cmdl_parser.parse_args(["--db", same_path])
            with mock.patch.dict(os.environ, {GLOBAL_DB_ENV: same_path}):
                primary, ledger = cli_mod.resolve_db_targets(opts)
            self.assertEqual(same_path, primary)
            self.assertIsNone(ledger)

            # Windows is case-insensitive: a differently-cased --db names the
            # same file and must not open a second (double-writing) connection.
            if os.name == "nt":
                cased = same_path[:-len("global.db")] + "GLOBAL.DB"
                opts_cased = cli_mod.cmdl_parser.parse_args(["--db", cased])
                with mock.patch.dict(os.environ, {GLOBAL_DB_ENV: same_path}):
                    primary, ledger = cli_mod.resolve_db_targets(opts_cased)
                self.assertEqual(cased, primary)
                self.assertIsNone(ledger)

            # Different paths: the ledger is opened as the mirror
            other_path = os.path.join(tmp_dir, "other.db")
            with mock.patch.dict(os.environ, {GLOBAL_DB_ENV: other_path}):
                primary, ledger = cli_mod.resolve_db_targets(opts)
            self.assertEqual(same_path, primary)
            self.assertIsNotNone(ledger)
            close_all(ledger)

    def test_mirror_failure_degrades(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            primary = FantiaDlDatabase(os.path.join(tmp_dir, "primary.db"))
            broken = FantiaDlDatabase(os.path.join(tmp_dir, "broken.db"))
            broken.conn.close()  # subsequent writes raise sqlite3.ProgrammingError
            primary.mirror = broken

            stderr = io.StringIO()
            with mock.patch("sys.stderr", stderr):
                primary.insert_post(1, "title", 10, 1700000000, 1700000001)
                primary.insert_url("https://fantia.jp/posts/1")  # mirror already detached

            self.assertEqual(1, stderr.getvalue().count("Warning:"))
            self.assertIn("global ledger write failed", stderr.getvalue())
            self.assertTrue(primary._mirror_failed)
            self.assertIsNone(primary.mirror)
            # Primary is unaffected
            self.assertIsNotNone(primary.find_post(1))
            self.assertTrue(primary.is_url_downloaded("https://fantia.jp/posts/1"))

            close_all(primary, broken)


if __name__ == "__main__":
    unittest.main()
