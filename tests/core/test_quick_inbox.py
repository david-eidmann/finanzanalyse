"""Where the quick inbox is (core/quick_inbox.py): only computed, nothing read or created - the repo's
inbox/ is never touched here."""
import unittest

from papierkram.core.config import Config
from papierkram.core.data_dir import DataDir
from papierkram.core.errors import ConfigError
from papierkram.core.quick_inbox import QuickInbox
from support.scratch_dirs import TempDirTestCase


def config(**eingang) -> Config:
    return Config.from_dict({"eingang": eingang} if eingang else {})


class QuickInboxTest(TempDirTestCase):
    def test_default_only_for_the_default_data_dir(self):
        repo = DataDir.repo_root()
        self.assertEqual((repo / "inbox").resolve(), QuickInbox.of(DataDir(repo / "daten"), config()))
        self.assertIsNone(QuickInbox.of(DataDir(self.tmp / "daten"), config()))

    def test_setting_wins_and_empty_switches_it_off(self):
        data = DataDir(self.tmp / "daten")
        self.assertEqual((self.tmp / "schnell").resolve(), QuickInbox.of(data, config(ordner=str(self.tmp / "schnell"))))
        repo = DataDir.repo_root()
        self.assertIsNone(QuickInbox.of(DataDir(repo / "daten"), config(ordner="")))

    def test_invalid_settings(self):
        data = DataDir(self.tmp / "daten")
        for bad in (config(ordner="relativ/inbox"), config(ordner=3), config(ordner=str(self.tmp), x="y"),
                    config(ordner=str(self.tmp)), config(ordner=str(self.tmp / "daten" / "inbox"))):
            with self.assertRaises(ConfigError):
                QuickInbox.of(data, bad)


if __name__ == "__main__":
    unittest.main()
