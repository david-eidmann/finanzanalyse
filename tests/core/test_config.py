import datetime
import tomllib
import unittest
from pathlib import Path

from finanzanalyse.core.config import Config
from finanzanalyse.core.errors import ConfigError
from support.scratch_dirs import TempDirTestCase


class ConfigTest(TempDirTestCase):
    def test_default_template_parses_to_defaults(self):
        text = Config().to_toml()
        self.assertIn("# Sicherung", text)  # commented template
        self.assertEqual(Config.from_dict(tomllib.loads(text)), Config())

    def test_load_or_create_writes_template_once(self):
        path = self.tmp / "settings.toml"
        c = Config.load_or_create(path)
        self.assertEqual(c, Config())
        path.write_text('[backup]\nkeep_days = 3\n', encoding="utf-8")
        self.assertEqual(Config.load_or_create(path).backup_keep_days, 3)

    def test_round_trip_with_module_sections(self):
        c = Config(backup_keep_days=4, backup_cloud_dir=r"X:\Cloud ordner\fin",
                   backup_keyring_service="test-svc", backup_auto_after_hours=2.5)
        c.sections = {"mail": {"thunderbird_profile": "C:\\tb\\p", "accounts": ["a", "b"],
                               "since": datetime.date(2024, 1, 1), "nested": {"x": 1}},
                      "banking": {"rules": [{"name": "r1", "on": True}, {"name": "r2", "on": False}]}}
        path = self.tmp / "s.toml"
        c.save(path)
        self.assertEqual(Config.load(path), c)
        self.assertFalse((self.tmp / "temp_s.toml").exists())

    def test_section_access(self):
        c = Config.from_dict({"mail": {"a": 1}})
        self.assertEqual(c.section("mail"), {"a": 1})
        self.assertEqual(c.section("absent"), {})
        with self.assertRaises(ConfigError):
            c.section("backup")

    def test_invalid_values(self):
        bad = [{"backup": {"keep_days": 0}}, {"backup": {"keep_days": True}},
               {"backup": {"cloud_dir": 5}}, {"backup": {"keyring_service": ""}},
               {"backup": {"auto_after_hours": -1}}, {"backup": {"typo": 1}},
               {"backup": []}, {"toplevel_scalar": 1},
               {"backup": {"cloud_dir": "backups/fin"}}, {"backup": {"cloud_dir": "G:fin"}}]
        for data in bad:
            with self.subTest(data=data):
                with self.assertRaises(ConfigError):
                    Config.from_dict(data)

    def test_cloud_dir_from_the_command_line_becomes_absolute(self):
        c = Config()
        c.set_cloud_dir("  cloud/fin ")
        self.assertTrue(Path(c.backup_cloud_dir).is_absolute())
        self.assertEqual(Path(c.backup_cloud_dir), Path.cwd() / "cloud" / "fin")
        path = self.tmp / "s.toml"
        c.save(path)
        self.assertEqual(Config.load(path), c, "what init writes can be read again")
        c.set_cloud_dir("")
        self.assertEqual(c.backup_cloud_dir, "")

    def test_broken_toml_and_missing_file(self):
        path = self.tmp / "settings.toml"
        with self.assertRaises(ConfigError):
            Config.load(path)
        path.write_text("[backup\n", encoding="utf-8")
        with self.assertRaisesRegex(ConfigError, "settings.toml"):
            Config.load(path)


if __name__ == "__main__":
    unittest.main()
