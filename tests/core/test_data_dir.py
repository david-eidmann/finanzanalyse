import os
import unittest
from unittest import mock

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.core.errors import DataDirError
from support.scratch_dirs import TempDirTestCase


class DataDirTest(TempDirTestCase):
    def test_resolution_order(self):
        cli, env = self.tmp / "cli", self.tmp / "env"
        with mock.patch.dict(os.environ, {DataDir.ENV_VAR: str(env)}):
            self.assertEqual(DataDir.resolve(str(cli)).root, cli.resolve())
            self.assertEqual(DataDir.resolve(None).root, env.resolve())
        with mock.patch.dict(os.environ, {DataDir.ENV_VAR: ""}):
            self.assertEqual(DataDir.resolve(None).root, (DataDir.repo_root() / "daten").resolve())

    def test_repo_root_is_this_checkout(self):
        root = DataDir.repo_root()
        self.assertTrue((root / "pyproject.toml").is_file())
        self.assertTrue((root / "src" / "finanzanalyse").is_dir())

    def test_repo_root_missing(self):
        (self.tmp / "pyproject.toml").write_text('[project]\nname = "anderes"\n', encoding="utf-8")
        with self.assertRaises(DataDirError):
            DataDir.repo_root(self.tmp / "x" / "y.py")
        sub = self.tmp / "repo"
        sub.mkdir()
        (sub / "pyproject.toml").write_text('[project]\nname = "finanzanalyse"\n', encoding="utf-8")
        self.assertEqual(DataDir.repo_root(sub / "src" / "a.py"), sub.resolve())

    def test_layout_and_create(self):
        d = DataDir(self.tmp / "daten")
        self.assertFalse(d.is_initialized())
        with self.assertRaises(DataDirError):
            d.require_initialized()
        d.create()
        d.create()  # idempotent
        for sub in (d.inbox, d.bank, d.backups):
            self.assertTrue(sub.is_dir())
        self.assertEqual(d.db_path.name, "finanz.db")
        self.assertEqual(d.mail_index_path.name, "mail_index.db")
        self.assertEqual(d.log_path.name, "finanzanalyse.log")
        d.settings_path.write_text("", encoding="utf-8")
        d.db_path.write_bytes(b"")
        self.assertTrue(d.is_initialized())


if __name__ == "__main__":
    unittest.main()
