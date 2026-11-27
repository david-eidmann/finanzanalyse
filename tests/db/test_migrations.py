import shutil
import sqlite3
import unittest

from finanzanalyse.core.errors import MigrationError
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.temp_dirs import TempDirTestCase


class MigrationRunnerTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.mdir = self.tmp / "migrations"
        self.mdir.mkdir()
        self.db = Database(self.tmp / "t.db")
        self.calls = []

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def write(self, name, sql):
        (self.mdir / name).write_text(sql, encoding="utf-8")

    def runner(self):
        return MigrationRunner(self.db, self.mdir, before_apply=lambda p: self.calls.append([m.filename for m in p]))

    def applied(self):
        return [r["filename"] for r in self.db.query("SELECT filename FROM schema_migration ORDER BY filename")]

    def test_fresh_then_incremental(self):
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER);")
        self.assertEqual([m.filename for m in self.runner().migrate()], ["0001_a.sql"])
        self.assertEqual(self.calls, [], "no backup for a fresh database")
        self.assertEqual(self.runner().migrate(), [])
        self.write("0002_b.sql", "CREATE TABLE b (y INTEGER);")
        self.runner().migrate()
        self.assertEqual(self.calls, [["0002_b.sql"]], "backup before migrating an existing database")
        self.assertEqual(self.applied(), ["0001_a.sql", "0002_b.sql"])

    def test_out_of_order_number_is_applied(self):
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER);")
        self.write("0300_analysis.sql", "CREATE TABLE c (z INTEGER);")
        self.runner().migrate()
        self.write("0100_banking.sql", "CREATE TABLE b (y INTEGER);")  # arrives later, lower number
        applied = self.runner().migrate()
        self.assertEqual([m.filename for m in applied], ["0100_banking.sql"])
        self.assertIn("b", self.db.table_names())

    def test_failing_migration_rolls_back_completely(self):
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER);")
        self.runner().migrate()
        self.write("0002_bad.sql", "CREATE TABLE b (y INTEGER);\nINSERT INTO nope VALUES (1);")
        with self.assertRaisesRegex(MigrationError, "0002_bad.sql"):
            self.runner().migrate()
        self.assertNotIn("b", self.db.table_names())
        self.assertEqual(self.applied(), ["0001_a.sql"])
        self.assertTrue(self.db.query_one("PRAGMA foreign_keys")[0])

    def test_inconsistencies_raise(self):
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER);")
        self.runner().migrate()
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER, y TEXT);")
        with self.assertRaisesRegex(MigrationError, "geändert"):
            self.runner().migrate()
        (self.mdir / "0001_a.sql").unlink()
        with self.assertRaisesRegex(MigrationError, "fehlt"):
            self.runner().migrate()

    def test_bad_files_raise(self):
        cases = [("0005_x.sql", "0005_y.sql"), ("5_x.sql",), ("0006_Gross.sql",)]
        for names in cases:
            with self.subTest(names=names):
                for p in self.mdir.iterdir():
                    p.unlink()
                for n in names:
                    self.write(n, "SELECT 1;")
                with self.assertRaises(MigrationError):
                    self.runner().available()
        for p in self.mdir.iterdir():
            p.unlink()
        self.write("0007_tx.sql", "BEGIN;\nCREATE TABLE t (x);\nCOMMIT;")
        with self.assertRaisesRegex(MigrationError, "BEGIN/COMMIT"):
            self.runner().available()

    def test_trigger_with_begin_end_is_allowed(self):
        self.write("0001_t.sql", "CREATE TABLE t (x INTEGER, n INTEGER DEFAULT 0);\n"
                                 "CREATE TRIGGER tr AFTER INSERT ON t BEGIN\n"
                                 "  UPDATE t SET n = 1 WHERE rowid = new.rowid;\nEND;")
        self.runner().migrate()
        self.db.execute("INSERT INTO t (x) VALUES (1)")
        self.assertEqual(self.db.query_one("SELECT n FROM t")[0], 1)


class CoreSchemaTest(TempDirTestCase):
    """migration 0001 of the real migrations folder"""

    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp / "finanz.db")
        MigrationRunner(self.db).migrate()

    def tearDown(self):
        self.db.close()
        super().tearDown()

    def account(self, number="4711"):
        return self.db.execute(
            "INSERT INTO account (bank, account_number, kind, name, storage_key) VALUES (?, ?, 'giro', 'Test', ?)",
            ("Testbank", number, f"testbank/{number}")).lastrowid

    def import_file(self, account_id, sha="a" * 64):
        return self.db.execute(
            "INSERT INTO import_file (sha256, account_id, format, original_name, stored_path, size_bytes, row_count)"
            " VALUES (?, ?, 'test_csv', 'x.csv', ?, 10, 1)", (sha, account_id, f"bank/testbank/{sha}.csv")).lastrowid

    def tx(self, account_id, file_id, key, booking_date="2026-01-31", amount=-1234):
        return self.db.execute(
            "INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, import_file_id, dedup_key, raw)"
            " VALUES (?, ?, ?, 'csv', ?, ?, 'roh')", (account_id, booking_date, amount, file_id, key)).lastrowid

    def test_all_core_tables_exist(self):
        expected = {"account", "import_file", "bank_transaction", "balance_checkpoint", "category",
                    "category_rule", "transaction_category", "document", "contract", "contract_payee",
                    "contract_premium", "document_link", "contract_transaction", "schema_migration"}
        self.assertLessEqual(expected, self.db.table_names())
        self.assertEqual(self.db.integrity_problems(), [])

    def test_dedup_key_unique_per_account(self):
        a, b = self.account("1"), self.account("2")
        fa, fb = self.import_file(a, "a" * 64), self.import_file(b, "b" * 64)
        self.tx(a, fa, "k1")
        self.tx(b, fb, "k1")  # same key on another account is fine
        with self.assertRaises(sqlite3.IntegrityError):
            self.tx(a, fa, "k1")
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO bank_transaction (account_id, booking_date, amount_cents, source, "
            "import_file_id, dedup_key, raw) VALUES (?, '2026-01-31', 1, 'csv', ?, 'k1', 'r')", (a, fa))
        self.assertEqual(cursor.rowcount, 0, "an importer inserts with OR IGNORE: idempotent")

    def test_checks(self):
        a = self.account()
        f = self.import_file(a)
        for bad in [lambda: self.tx(a, f, "d1", booking_date="31.01.2026"),
                    lambda: self.tx(a, f, "d2", booking_date="2026-02-30"),
                    lambda: self.tx(999, f, "d3"),
                    lambda: self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key)"
                                            " VALUES ('B', '1', 'girokonto', 'n', 'b/1')"),
                    lambda: self.db.execute("INSERT INTO bank_transaction (account_id, booking_date, amount_cents,"
                                            " source, dedup_key, raw) VALUES (?, '2026-01-01', 1, 'csv', 'x', 'r')", (a,)),
                    lambda: self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('bank/x', 'versicherung', 't')"),
                    lambda: self.db.execute("INSERT INTO category_rule (category_id, name) VALUES (1, 'leer')")]:
            with self.assertRaises(sqlite3.IntegrityError):
                bad()

    def test_index_tables_rebuild_keeps_links(self):
        a = self.account()
        t = self.tx(a, self.import_file(a), "k")
        self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('versicherung/test_kfz', 'versicherung', 'Kfz')")
        self.db.execute("INSERT INTO document (path, sha256, akte_key, kind, title, size_bytes) VALUES "
                        "('akten/versicherung/test_kfz/dokumente/2026-01-01_police_x.pdf', ?, 'versicherung/test_kfz', 'police', 'x', 1)",
                        ("c" * 64,))
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES ('akten/versicherung/test_kfz/dokumente/2026-01-01_police_x.pdf', ?, ?, 'manual')", ("c" * 64, t))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                        "VALUES ('versicherung/test_kfz', ?, 'auto')", (t,))
        with self.db.transaction():
            for table in ("document", "contract_premium", "contract_payee", "contract"):
                self.db.execute(f"DELETE FROM {table}")
        self.assertEqual(self.db.query_one("SELECT count(*) FROM document_link")[0], 1)
        self.assertEqual(self.db.query_one("SELECT count(*) FROM contract_transaction")[0], 1)

    def test_transaction_category_rule_consistency(self):
        a = self.account()
        t = self.tx(a, self.import_file(a), "k")
        cat = self.db.execute("INSERT INTO category (name, kind) VALUES ('Lebensmittel', 'expense')").lastrowid
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) "
                            "VALUES (?, ?, 'rule')", (t, cat))
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) "
                        "VALUES (?, ?, 'manual')", (t, cat))
        with self.assertRaises(sqlite3.IntegrityError):  # same name on the top level twice
            self.db.execute("INSERT INTO category (name, kind) VALUES ('Lebensmittel', 'expense')")


class DatabaseTest(TempDirTestCase):
    def test_pragmas_and_transactions(self):
        with Database(self.tmp / "x.db") as db:
            self.assertEqual(db.query_one("PRAGMA journal_mode")[0], "wal")
            self.assertEqual(db.query_one("PRAGMA foreign_keys")[0], 1)
            db.execute("CREATE TABLE t (x INTEGER)")
            with self.assertRaises(RuntimeError):
                with db.transaction():
                    db.execute("INSERT INTO t VALUES (1)")
                    raise RuntimeError
            with db.transaction():
                db.execute("INSERT INTO t VALUES (2)")
                with self.assertRaises(RuntimeError):
                    with db.transaction():  # nested -> savepoint
                        db.execute("INSERT INTO t VALUES (3)")
                        raise RuntimeError
            self.assertEqual([r["x"] for r in db.query("SELECT x FROM t")], [2])

    def test_real_migrations_folder_is_consistent(self):
        shutil.copytree(DEFAULT_DIR, self.tmp / "m")
        with Database(self.tmp / "y.db") as db:
            runner = MigrationRunner(db, self.tmp / "m")
            self.assertTrue(runner.migrate())
            self.assertEqual(runner.pending(), [])


if __name__ == "__main__":
    unittest.main()
