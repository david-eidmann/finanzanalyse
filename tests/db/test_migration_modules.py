"""Which module owns a migration number, and that a failing migration names it."""
import unittest

from finanzanalyse.core.errors import MigrationError
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_modules import MigrationModules
from finanzanalyse.db.migration_runner import MigrationRunner
from support.scratch_dirs import TempDirTestCase


class MigrationModulesTest(unittest.TestCase):
    def test_owner_by_range(self):
        for number, owner in ((1, "Fundament"), (99, "Fundament"), (100, "banking"), (250, "documents"),
                              (300, "analysis"), (499, "contracts"), (500, "depot"), (650, "mail"),
                              (799, "automation"), (800, "kein Modul")):
            with self.subTest(number=number):
                self.assertEqual(MigrationModules.owner(number), owner)

    def test_describe(self):
        self.assertEqual(MigrationModules.describe("0310_x.sql"),
                         "0310_x.sql (Modul analysis, Nummernbereich 0300-0399)")
        self.assertIn("keinem Modul-Bereich", MigrationModules.describe("0900_x.sql"))
        self.assertEqual(MigrationModules.describe("abc.sql"), "abc.sql")


class FailingMigrationNamesItsOwnerTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.mdir = self.tmp / "migrations"
        self.mdir.mkdir()
        self.db = Database(self.tmp / "t.db")
        self.addCleanup(self.db.close)

    def write(self, name, sql):
        (self.mdir / name).write_text(sql, encoding="utf-8")

    def test_colliding_table_names_the_file_module_and_sqlite_message(self):
        self.write("0100_banking.sql", "CREATE TABLE gemeinsam (x INTEGER);")
        self.write("0300_analysis.sql", "CREATE TABLE neu (y INTEGER);\nCREATE TABLE gemeinsam (z INTEGER);")
        with self.assertRaises(MigrationError) as cm:
            MigrationRunner(self.db, self.mdir).migrate()
        text = str(cm.exception)
        self.assertIn("0300_analysis.sql (Modul analysis, Nummernbereich 0300-0399)", text)
        self.assertIn("table gemeinsam already exists", text)
        self.assertIn("Nummernbereich und Tabellennamen prüfen", text)
        self.assertIn("finanz backup run", text)
        self.assertNotIn("\b", text)

    def test_no_partial_schema_after_the_second_statement_fails(self):
        self.write("0300_analysis.sql", "CREATE TABLE erste (x INTEGER);\nINSERT INTO gibtsnicht VALUES (1);")
        with self.assertRaises(MigrationError):
            MigrationRunner(self.db, self.mdir).migrate()
        self.assertNotIn("erste", self.db.table_names())
        self.assertEqual(self.db.query("SELECT filename FROM schema_migration"), [])

    def test_duplicate_number_names_both_owners(self):
        self.write("0310_a.sql", "CREATE TABLE a (x INTEGER);")
        self.write("0310_b.sql", "CREATE TABLE b (x INTEGER);")
        with self.assertRaisesRegex(MigrationError, r"0310_a.sql \(Modul analysis"):
            MigrationRunner(self.db, self.mdir).migrate()


if __name__ == "__main__":
    unittest.main()
