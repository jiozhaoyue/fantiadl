import json
import os
import tempfile
import unittest

from fantiadl import fantiadl as cli_mod
from fantiadl.models import (
    FANTIA_URL_RE,
    guess_extension,
    sanitize_for_path,
    FantiaDownloader,
)


class LoadConfigPriorityTests(unittest.TestCase):
    """config.json must not override options set explicitly on the CLI."""

    def make_args(self, **overrides):
        # Parse real CLI args so argparse defaults are populated, then apply
        # overrides as if the user typed them.
        args = cli_mod.cmdl_parser.parse_args([])
        for key, value in overrides.items():
            setattr(args, key, value)
        return args

    def write_config(self, tmp_dir, data):
        config_file = os.path.join(tmp_dir, "config.json")
        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return config_file

    def test_cli_explicit_value_wins_over_config(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = self.make_args(max_retries=3)
            args.config_file = self.write_config(tmp_dir, {"max_retries": 99})

            cli_mod.load_config(args)

            self.assertEqual(3, args.max_retries)

    def test_config_applies_when_cli_not_set(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = self.make_args()
            args.config_file = self.write_config(tmp_dir, {"max_retries": 42})

            cli_mod.load_config(args)

            self.assertEqual(42, args.max_retries)

    def test_store_true_cli_flag_wins_over_config(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = self.make_args(use_server_filenames=True)
            args.config_file = self.write_config(tmp_dir, {"use_server_filenames": False})

            cli_mod.load_config(args)

            self.assertTrue(args.use_server_filenames)

    def test_config_bool_applies_when_flag_not_given(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = self.make_args()
            args.config_file = self.write_config(tmp_dir, {"use_server_filenames": True})

            cli_mod.load_config(args)

            self.assertTrue(args.use_server_filenames)

    def test_config_alias_maps_ignore_errors(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            args = self.make_args()
            args.config_file = self.write_config(tmp_dir, {"ignore_errors": True})

            cli_mod.load_config(args)

            self.assertTrue(args.continue_on_error)


class RenderDirTemplateTests(unittest.TestCase):
    def make_downloader(self):
        downloader = FantiaDownloader.__new__(FantiaDownloader)
        downloader.directory = "/out"
        return downloader

    def test_default_style_template(self):
        downloader = self.make_downloader()
        result = downloader._render_dir_template(
            "{fanclub}/{post_id}", fanclub="creator name", post_id=123
        )
        self.assertEqual(os.path.join("/out", "creator name", "123"), result)

    def test_title_token_included(self):
        downloader = self.make_downloader()
        result = downloader._render_dir_template(
            "{fanclub}/{post_id}/{title}", fanclub="fc", post_id=1, title="my post"
        )
        self.assertEqual(os.path.join("/out", "fc", "1", "my post"), result)

    def test_unknown_token_renders_empty(self):
        downloader = self.make_downloader()
        result = downloader._render_dir_template(
            "{fanclub}/{missing}", fanclub="fc"
        )
        self.assertEqual(os.path.join("/out", "fc"), result)

    def test_slash_in_token_value_is_sanitized(self):
        downloader = self.make_downloader()
        result = downloader._render_dir_template(
            "{fanclub}/{post_id}", fanclub="a/b", post_id=1
        )
        self.assertEqual(os.path.join("/out", "a b", "1"), result)


class SanitizeAndExtensionTests(unittest.TestCase):
    def test_sanitize_replaces_illegal_chars(self):
        self.assertEqual("a b", sanitize_for_path("a/b"))
        self.assertEqual("a b", sanitize_for_path("a:b"))
        self.assertEqual("a b", sanitize_for_path("a\\b"))

    def test_sanitize_strips_trailing_dots_and_spaces(self):
        self.assertEqual("abc", sanitize_for_path("abc."))
        self.assertEqual("abc", sanitize_for_path("abc "))

    def test_guess_extension_from_mimetype(self):
        self.assertEqual(".jpg", guess_extension("image/jpeg", "https://x/a"))
        self.assertEqual(".png", guess_extension("image/png", "https://x/a"))

    def test_guess_extension_falls_back_to_url(self):
        self.assertEqual(".webp", guess_extension("application/octet-stream", "https://x/a.webp?token=1"))

    def test_guess_extension_unknown(self):
        self.assertEqual(".unknown", guess_extension("application/octet-stream", "https://x/noext"))


class UrlRegexTests(unittest.TestCase):
    def test_matches_fanclub_url(self):
        m = FANTIA_URL_RE.match("https://fantia.jp/fanclubs/123")
        self.assertIsNotNone(m)
        self.assertEqual(("fanclubs", "123"), m.groups())

    def test_matches_post_url(self):
        m = FANTIA_URL_RE.match("https://fantia.jp/posts/456")
        self.assertIsNotNone(m)
        self.assertEqual(("posts", "456"), m.groups())

    def test_matches_www_variant(self):
        m = FANTIA_URL_RE.match("https://www.fantia.jp/posts/456")
        self.assertIsNotNone(m)

    def test_rejects_other_hosts(self):
        self.assertIsNone(FANTIA_URL_RE.match("https://example.com/posts/456"))


if __name__ == "__main__":
    unittest.main()
