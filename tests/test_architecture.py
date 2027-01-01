import os
import tempfile
import threading
import time
import unittest
from unittest import mock

from fantiadl import fantiadl as cli_mod
from fantiadl.db import FantiaDlDatabase
from fantiadl.extractor import FantiaExtractor, MediaTask
from fantiadl.models import FantiaDownloader
from fantiadl.scheduler import DownloadScheduler
from fantiadl.transport import FantiaTransport, PermanentHTTPError


class SchedulerParallelismTests(unittest.TestCase):
    def test_parallel_execution_overlaps_and_preserves_order(self):
        scheduler = DownloadScheduler(concurrency=4)
        active = 0
        peak_active = 0
        lock = threading.Lock()

        def worker(item):
            nonlocal active, peak_active
            with lock:
                active += 1
                peak_active = max(peak_active, active)
            time.sleep(0.08)
            with lock:
                active -= 1
            return item * 10

        start = time.monotonic()
        results = scheduler.run_tasks([1, 2, 3, 4], worker)
        elapsed = time.monotonic() - start

        self.assertEqual([10, 20, 30, 40], results)
        self.assertGreaterEqual(peak_active, 2, "Tasks should execute concurrently")
        self.assertLess(elapsed, 0.25, "4 x 80ms tasks should overlap well under 250ms")

    def test_sequential_mode_runs_inline_on_caller_thread(self):
        scheduler = DownloadScheduler(concurrency=1)
        caller_tid = threading.get_ident()
        seen_tids = []

        def worker(x):
            seen_tids.append(threading.get_ident())
            return x + 1

        self.assertEqual([2, 3, 4], scheduler.run_tasks([1, 2, 3], worker))
        self.assertEqual([caller_tid, caller_tid, caller_tid], seen_tids)


class TransportPolicyTests(unittest.TestCase):
    def test_permanent_403_fails_fast_without_retrying(self):
        transport = FantiaTransport(max_retries=5, retry_wait_time=0.01)
        resp = mock.MagicMock()
        resp.status_code = 403
        resp.url = "https://fantia.jp/posts/1/download/2"
        resp.headers = {}

        with mock.patch.object(transport, "request", return_value=resp) as req_mock:
            ok = transport.download_file_resumable(
                "https://fantia.jp/posts/1/download/2",
                "/tmp/fantiadl_nonexistent_test.bin",
            )
        self.assertFalse(ok)
        self.assertEqual(1, req_mock.call_count, "403 must fail fast on attempt 1")

    def test_connection_pool_scales_with_concurrency(self):
        transport = FantiaTransport(concurrency=8)
        adapter = transport.session.get_adapter("https://fantia.jp")
        self.assertGreaterEqual(adapter._pool_maxsize, 32)


class ExtractorUnitTests(unittest.TestCase):
    def test_extract_photo_gallery_and_blog_tasks(self):
        gallery_content = {
            "id": 101,
            "category": "photo_gallery",
            "post_content_photos": [
                {"url": {"original": "https://cc.fantia.jp/a.jpg"}},
                {"url": {"original": "https://cc.fantia.jp/b.png"}},
            ],
        }
        cat, tasks, embeds = FantiaExtractor.extract_content_tasks(
            gallery_content, "/tmp/post", "My Gallery", use_server_filenames=False
        )
        self.assertEqual("photo_gallery", cat)
        self.assertEqual([], embeds)
        self.assertEqual(2, len(tasks))
        self.assertIsInstance(tasks[0], MediaTask)
        self.assertEqual("https://cc.fantia.jp/a.jpg", tasks[0].url)
        self.assertEqual(0, tasks[0].index)
        self.assertEqual(1, tasks[1].index)

        blog_content = {
            "id": 102,
            "category": "blog",
            "comment": '{"ops":[{"insert":{"fantiaImage":{"original_url":"/uploads/1.jpg"}}},{"insert":"text"}]}',
        }
        cat2, tasks2, _ = FantiaExtractor.extract_content_tasks(
            blog_content, "/tmp/post", "Blog Post", use_server_filenames=True
        )
        self.assertEqual("blog", cat2)
        self.assertEqual(1, len(tasks2))
        self.assertEqual("https://fantia.jp/uploads/1.jpg", tasks2[0].url)


class DatabaseThreadSafetyTests(unittest.TestCase):
    def test_concurrent_inserts_across_threads(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            db = FantiaDlDatabase(os.path.join(tmp_dir, "concurrent.db"))
            scheduler = DownloadScheduler(concurrency=8)

            def insert_one(i):
                url = f"https://cc.fantia.jp/img_{i}.jpg"
                db.insert_url(url)
                return db.is_url_downloaded(url)

            results = scheduler.run_tasks(range(40), insert_one)
            self.assertTrue(all(results))
            db.close()


class CliConcurrencyOptionTests(unittest.TestCase):
    def test_cli_concurrency_flag_and_default(self):
        default_args = cli_mod.cmdl_parser.parse_args([])
        self.assertEqual(4, default_args.concurrency)

        explicit_args = cli_mod.cmdl_parser.parse_args(["-j", "8"])
        self.assertEqual(8, explicit_args.concurrency)

    def test_downloader_parallel_photo_gallery_facade(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            dl = FantiaDownloader(session_arg="", directory=tmp_dir, skip_login=True, concurrency=4)
            content = {
                "id": 999,
                "visible_status": "visible",
                "category": "photo_gallery",
                "title": "Parallel Test",
                "comment": "",
                "foreign_plan_price": 0,
                "currency_code": "JPY",
                "parent_post": {"url": "/posts/12345"},
                "post_content_photos": [
                    {"url": {"original": f"https://cc.fantia.jp/{i}.jpg"}} for i in range(4)
                ],
            }
            calls = []
            lock = threading.Lock()

            def fake_photo(url, idx, gallery_dir):
                time.sleep(0.05)
                with lock:
                    calls.append(idx)
                return True

            with mock.patch.object(dl, "download_photo", side_effect=fake_photo):
                ok = dl.download_post_content(content, tmp_dir, "Parallel Test")
            self.assertTrue(ok)
            self.assertEqual({0, 1, 2, 3}, set(calls))


if __name__ == "__main__":
    unittest.main()
