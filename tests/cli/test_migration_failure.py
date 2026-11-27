"""A migration that fails (here: a colliding CREATE TABLE) stops init and database commands with a
plain 'Fehler:' naming its module; the database stays as it was and 'finanz backup ...' keeps working."""
import shutil
import sqlite3

from finanzanalyse.db.migration_runner import DEFAULT_DIR
from support.cli_case import CliCase


class MigrationFailureCommandsTest(CliCase):
    def setUp(self):
        super().setUp()
        self.mdir = self.tmp / "migrations"
        shutil.copytree(DEFAULT_DIR, self.mdir)

    def setup_installation(self):
        self.assertEqual(self.finanz("init", "--cloud-dir", str(self.cloud), migrations_dir=self.mdir)[0], 0)
        self.assertEqual(self.finanz("backup", "key", "create")[0], 0)
        self.assertEqual(self.finanz("backup", "run")[0], 0)

    def add_colliding_migration(self):
        (self.mdir / "0399_kollision.sql").write_text(
            "CREATE TABLE halb_fertig (x INTEGER);\nCREATE TABLE account (y INTEGER);", encoding="utf-8")

    def test_init_fails_loudly_and_names_the_module(self):
        self.setup_installation()
        self.add_colliding_migration()
        code, out, err = self.finanz("init", migrations_dir=self.mdir)
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("Fehler:"), err)
        self.assertNotIn("Traceback", err)
        self.assertIn("0399_kollision.sql (Modul analysis, Nummernbereich 0300-0399)", err)
        self.assertIn("table account already exists", err)
        self.assertIn("Sicherheitskopie vor dem Versuch: finanz-before-migration-", err)
        self.assertEqual(len(list((self.data / "backups").glob("finanz-before-migration-*.db"))), 1)
        con = sqlite3.connect(self.data / "finanz.db")
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            con.close()
        self.assertNotIn("halb_fertig", tables, "no partial schema")

    def test_backup_run_and_verify_still_work_with_a_pending_failing_migration(self):
        self.setup_installation()
        self.add_colliding_migration()
        self.assertEqual(self.finanz("init", migrations_dir=self.mdir)[0], 1)
        code, out, err = self.finanz("backup", "run", migrations_dir=self.mdir)
        self.assertEqual(code, 0, out + err)
        code, out, err = self.finanz("backup", "verify", migrations_dir=self.mdir)
        self.assertEqual(code, 0, out + err)
