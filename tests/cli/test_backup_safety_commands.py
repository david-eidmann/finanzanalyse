"""Commands that must protect the data when something is already wrong: backup run despite a
failing migration, init after a lost database, backup run against a wrong cloud volume."""
import io
import shutil
import sqlite3
import unittest

from finanzanalyse.app_context import AppContext
from finanzanalyse.cli.output import Output
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.core.errors import MigrationError
from support.cli_case import CliCase
from support.drives import unused_drive


class BackupRunWithoutMigrationTest(CliCase):
    def test_backup_run_works_while_a_migration_fails(self):
        self.assertEqual(self.finanz("init")[0], 0)
        con = sqlite3.connect(self.data / "finanz.db")
        with con:
            con.execute("DELETE FROM schema_migration")  # 0001 is pending again and fails
        con.close()
        ctx = AppContext(DataDir(self.data), Output(io.StringIO(), io.StringIO()), key_backend=self.keyring)
        try:
            with self.assertRaises(MigrationError):  # every command that opens ctx.database
                ctx.database
        finally:
            ctx.close()
        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 0, out + err)
        backups = self.data / "backups"
        snapshot = next(backups.glob("finanz-????-??-??.db"))
        con = sqlite3.connect(snapshot)
        try:
            rows = con.execute("SELECT count(*) FROM schema_migration").fetchone()[0]
            accounts = con.execute("SELECT count(*) FROM account").fetchone()[0]
        finally:
            con.close()
        self.assertEqual((rows, accounts), (0, 0), "the database as it is, no migration attempted")
        self.assertEqual(list(backups.glob("finanz-before-migration-*")), [])


class InitAfterLostDatabaseTest(CliCase):
    def lose_database(self):
        for suffix in ("", "-wal", "-shm"):
            (self.data / f"finanz.db{suffix}").unlink(missing_ok=True)

    def test_local_backups_stop_init(self):
        self.finanz("init")
        self.assertEqual(self.finanz("backup", "run")[0], 0)
        self.lose_database()
        code, out, err = self.finanz("init")
        self.assertEqual(code, 1)
        self.assertIn("keine Datenbank finanz.db, aber Sicherungen", out)
        self.assertIn("lokal 1 Sicherung(en)", out)
        self.assertIn("finanz backup restore", out)
        self.assertIn("--new-db", err)
        self.assertFalse((self.data / "finanz.db").exists(), "no empty database behind Gunnar's back")
        self.assertEqual(self.finanz("backup", "restore")[0], 0)
        self.assertEqual(self.finanz("init")[0], 0, "with the database back init is normal again")

    def test_new_db_flag_creates_the_empty_database_anyway(self):
        self.finanz("init")
        self.finanz("backup", "run")
        self.lose_database()
        code, out, err = self.finanz("init", "--new-db")
        self.assertEqual(code, 0, out + err)
        self.assertTrue((self.data / "finanz.db").is_file())

    def test_cloud_backups_stop_init_on_a_new_machine(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        self.assertEqual(self.finanz("backup", "run")[0], 0)
        self.data = self.tmp / "neuer_rechner"
        code, out, err = self.finanz("init", "--cloud-dir", str(self.cloud))
        self.assertEqual(code, 1, out + err)
        self.assertIn("Cloud 1 verschlüsselte Sicherung(en)", out)
        self.assertIn("--source cloud", out)
        self.assertFalse(self.data.exists(), "init refused before creating anything")

    @unittest.skipUnless(unused_drive(), "braucht einen freien Laufwerksbuchstaben")
    def test_unreachable_cloud_stops_init_without_database(self):
        code, out, err = self.finanz("init", "--cloud-dir", unused_drive() + "My Drive\\fin")
        self.assertEqual(code, 1)
        self.assertIn("Cloud nicht prüfbar", out)
        self.assertEqual(self.finanz("init", "--cloud-dir", unused_drive() + "My Drive\\fin", "--new-db")[0], 0)

    def test_fresh_start_is_not_bothered(self):
        code, out, err = self.finanz("init", "--cloud-dir", str(self.cloud))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Sicherungen", out)


class AdoptCloudCommandTest(CliCase):
    def test_run_refuses_a_vanished_cloud_folder_until_adopted(self):
        self.finanz("init", "--cloud-dir", str(self.cloud))
        self.finanz("backup", "key", "create")
        self.assertEqual(self.finanz("backup", "run")[0], 0)
        shutil.rmtree(self.cloud)
        code, out, err = self.finanz("backup", "run")
        self.assertEqual(code, 1)
        self.assertIn("lokal: 2 Datei(en)", out)
        self.assertIn("--adopt-cloud", out)
        self.assertFalse(self.cloud.exists())
        code, out, err = self.finanz("backup", "run", "--adopt-cloud")
        self.assertEqual(code, 0, out + err)
        self.assertIn("bewusst als Sicherungsziel übernommen", out)
        self.assertEqual(self.finanz("backup", "verify")[0], 0)


if __name__ == "__main__":
    unittest.main()
