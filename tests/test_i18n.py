import unittest
from fantiadl import i18n


class I18nTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang(i18n.DEFAULT_LANG)

    def test_default_lang_is_english(self):
        self.assertEqual(i18n.DEFAULT_LANG, "en")
        i18n.set_lang(None)
        self.assertEqual(i18n.get_lang(), "en")
        self.assertIn("Loaded config from", i18n.t("loaded_config", path="config.json"))

    def test_switch_to_zh_and_back_to_en(self):
        i18n.set_lang("zh")
        self.assertEqual(i18n.get_lang(), "zh")
        self.assertIn("已加载配置文件", i18n.t("loaded_config", path="config.json"))
        i18n.set_lang("en")
        self.assertIn("Loaded config from", i18n.t("loaded_config", path="config.json"))

    def test_unknown_lang_falls_back_to_english(self):
        self.assertEqual(i18n.normalize_lang("fr-FR"), "en")
        self.assertEqual(i18n.normalize_lang("zh_CN"), "zh")

    def test_resolve_priority(self):
        self.assertEqual(i18n.resolve_lang(cli_lang="zh", config_lang="en", env_lang="en"), "zh")
        self.assertEqual(i18n.resolve_lang(cli_lang=None, config_lang="zh", env_lang="en"), "zh")
        self.assertEqual(i18n.resolve_lang(cli_lang=None, config_lang=None, env_lang="zh"), "zh")
        self.assertEqual(i18n.resolve_lang(cli_lang=None, config_lang=None, env_lang=""), "en")

    def test_catalog_key_parity(self):
        self.assertEqual(set(i18n.MESSAGES["en"].keys()), set(i18n.MESSAGES["zh"].keys()))


if __name__ == "__main__":
    unittest.main()
