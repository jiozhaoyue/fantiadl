#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""完整性校验模块测试。"""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fantiadl import verify as V


class VerifyTest(unittest.TestCase):
    def test_empty_file_fails(self):
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            p = f.name
        try:
            r = V.verify_file(p)
            self.assertFalse(r.ok)
            self.assertEqual(r.kind, "empty")
        finally:
            os.unlink(p)

    def test_missing_file_fails(self):
        r = V.verify_file("/nonexistent/path/file.mp4")
        self.assertFalse(r.ok)
        self.assertEqual(r.kind, "missing")

    def test_other_file_passes(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"hello")
            p = f.name
        try:
            r = V.verify_file(p)
            self.assertTrue(r.ok)
            self.assertEqual(r.kind, "other")
        finally:
            os.unlink(p)

    @unittest.skipUnless(V.shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_truncated_video_fails(self):
        src = None
        for root in ("D:/Business/Fantia/Fantiadl/katana2071", "/tmp"):
            if not os.path.isdir(root):
                continue
            for dp, _d, fs in os.walk(root):
                for n in fs:
                    if n.lower().endswith(".mp4"):
                        src = os.path.join(dp, n)
                        break
                if src:
                    break
            if src:
                break
        if not src or os.path.getsize(src) < 2000000:
            self.skipTest("no sample video available")
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            p = f.name
        try:
            with open(src, "rb") as g:
                f = open(p, "wb")
                f.write(g.read(1000000))
                f.close()
            r = V.verify_file(p)
            self.assertFalse(r.ok, "truncated video must fail full decode")
        finally:
            os.unlink(p)


if __name__ == "__main__":
    unittest.main()
