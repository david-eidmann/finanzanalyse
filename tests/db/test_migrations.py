import shutil
import sqlite3
import unittest

from finanzanalyse.core.errors import MigrationError
from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase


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

    def test_checksum_survives_crlf_checkout_and_bom(self):
        cr, lf, bom = chr(13), chr(10), bytes([0xEF, 0xBB, 0xBF])
        sql = lf.join(["CREATE TABLE a (x INTEGER);", "-- Kommentar mit Umlaut: ä", "CREATE TABLE b (y INTEGER);", ""])
        (self.mdir / "0001_a.sql").write_bytes(sql.encode("utf-8"))
        self.runner().migrate()
        recorded = self.db.query_one("SELECT checksum FROM schema_migration")[0]
        # what 'git checkout' with core.autocrlf=true or an editor makes of the same file
        for data in (sql.replace(lf, cr + lf).encode("utf-8"), bom + sql.encode("utf-8"),
                     sql.replace(lf, cr).encode("utf-8")):
            with self.subTest(data=data[:12]):
                (self.mdir / "0001_a.sql").write_bytes(data)
                self.assertEqual(self.runner().migrate(), [], "an applied migration stays accepted")
                self.assertEqual(self.runner().available()[0].checksum, recorded)
        (self.mdir / "0001_a.sql").write_bytes(sql.replace("INTEGER", "TEXT").encode("utf-8"))
        with self.assertRaisesRegex(MigrationError, "geändert"):
            self.runner().migrate()

    def test_migration_with_bom_and_crlf_runs(self):
        crlf = chr(13) + chr(10)
        text = "CREATE TABLE a (x INTEGER);" + crlf + "CREATE TABLE b (y);" + crlf
        (self.mdir / "0001_a.sql").write_bytes(bytes([0xEF, 0xBB, 0xBF]) + text.encode("utf-8"))
        self.runner().migrate()
        self.assertLessEqual({"a", "b"}, self.db.table_names())

    def test_migration_that_breaks_a_foreign_key_is_rolled_back(self):
        self.write("0001_a.sql", "CREATE TABLE p (id INTEGER PRIMARY KEY); "
                                 "CREATE TABLE c (p_id INTEGER NOT NULL REFERENCES p (id)); "
                                 "INSERT INTO p VALUES (1); INSERT INTO c VALUES (1);")
        self.runner().migrate()
        self.write("0002_drop.sql", "DELETE FROM p;")  # foreign keys are off inside a migration
        with self.assertRaisesRegex(MigrationError, "Fremdschlüssel"):
            self.runner().migrate()
        self.assertEqual(self.db.query_one("SELECT count(*) FROM p")[0], 1)
        self.assertEqual(self.applied(), ["0001_a.sql"])

    def test_applied_at_is_utc_like_every_timestamp(self):
        self.write("0001_a.sql", "CREATE TABLE a (x INTEGER);")
        self.runner().migrate()
        self.assertRegex(self.db.query_one("SELECT applied_at FROM schema_migration")[0],
                         "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")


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
            "INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, import_file_id, dedup_key)"
            " VALUES (?, ?, ?, 'csv', ?, ?)", (account_id, booking_date, amount, file_id, key)).lastrowid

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
            "import_file_id, dedup_key) VALUES (?, '2026-01-31', 1, 'csv', ?, 'k1')", (a, fa))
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
                                            " source, dedup_key) VALUES (?, '2026-01-01', 1, 'csv', 'x')", (a,)),
                    lambda: self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('bank/x', 'versicherung', 't')"),
                    lambda: self.db.execute("INSERT INTO category_rule (category_id, name) VALUES (1, 'leer')")]:
            with self.assertRaises(sqlite3.IntegrityError):
                bad()

    def test_index_tables_rebuild_keeps_links(self):
        a = self.account()
        t = self.tx(a, self.import_file(a), "k")
        path = "dokumente/2026/2026-01-01_beispiel-police_cccccccc.pdf"
        self.db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('versicherung/test_kfz', 'versicherung', 'Kfz')")
        self.db.execute("INSERT INTO document (sha256, path, sidecar_sha256, original_name, received_on, sender, title, "
                        "summary, deadline_text, action, size_bytes, transcription_source, transcription_model, "
                        "prompt_version, transcribed_on, input_tokens, output_tokens) VALUES "
                        "(?, ?, ?, 'x.pdf', '2026-01-02', '', 'x', '', '', '', 1, 'lokal', '', 0, '2026-01-02', 0, 0)",
                        ("c" * 64, path, "d" * 64))
        for table, values in (("document_tag", "'police', 'police'"), ("document_akte", "'versicherung/test_kfz'"),
                              ("document_reference", "1, 'Vertrag', 'V-1'")):
            self.db.execute(f"INSERT INTO {table} VALUES (?, {values})", ("c" * 64,))
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (path, "c" * 64, t))
        self.db.execute("INSERT INTO contract_transaction (akte_key, transaction_id, linked_by) "
                        "VALUES ('versicherung/test_kfz', ?, 'auto')", (t,))
        with self.db.transaction():
            for table in ("document_fts", "document", "contract_premium", "contract_payee", "contract"):
                self.db.execute(f"DELETE FROM {table}")
        self.assertEqual(self.db.query_one("SELECT count(*) FROM document_link")[0], 1)
        self.assertEqual(self.db.query_one("SELECT count(*) FROM contract_transaction")[0], 1)
        for table in ("document_tag", "document_akte", "document_reference"):
            self.assertEqual(self.db.query_one(f"SELECT count(*) FROM {table}")[0], 0, f"{table} cascades")

    def test_upgrade_to_the_archive_index_keeps_links(self):
        """a DB with every migration but those of the archive (0200 and the documents migrations built
        on it) and rows in the old akten index: 0200 replaces the index, document_link (truth) stays"""
        old = self.tmp / "vor_0200"
        old.mkdir()
        for sql in DEFAULT_DIR.glob("*.sql"):
            if not sql.name.startswith("02"):
                shutil.copy(sql, old / sql.name)
        db = Database(self.tmp / "alt.db")
        self.addCleanup(db.close)
        MigrationRunner(db, old).migrate()
        a = db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                       "VALUES ('Testbank', '1', 'giro', 'Test', 'testbank/1')").lastrowid
        f = db.execute("INSERT INTO import_file (sha256, account_id, format, original_name, stored_path, size_bytes, "
                       "row_count) VALUES (?, ?, 'test_csv', 'x.csv', 'bank/x.csv', 10, 1)", ("a" * 64, a)).lastrowid
        t = db.execute("INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, import_file_id, "
                       "dedup_key) VALUES (?, '2026-01-31', -1, 'csv', ?, 'k')", (a, f)).lastrowid
        db.execute("INSERT INTO contract (akte_key, area, title) VALUES ('versicherung/test_kfz', 'versicherung', 'Kfz')")
        old_path = "akten/versicherung/test_kfz/dokumente/2026-01-01_police_x.pdf"
        db.execute("INSERT INTO document (path, sha256, akte_key, kind, title, size_bytes) VALUES "
                   "(?, ?, 'versicherung/test_kfz', 'police', 'x', 1)", (old_path, "c" * 64))
        db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by, note) "
                   "VALUES (?, ?, ?, 'manual', 'Beleg')", (old_path, "c" * 64, t))
        applied = MigrationRunner(db).migrate()
        self.assertEqual([m.filename for m in applied][0], "0200_documents_archive.sql")
        self.assertTrue(all(m.filename.startswith("02") for m in applied))
        self.assertEqual(db.query_one("SELECT count(*) FROM document")[0], 0)
        self.assertIn("sidecar_sha256", [r["name"] for r in db.query("PRAGMA table_info(document)")])
        self.assertEqual(tuple(db.query_one("SELECT document_path, document_sha256, transaction_id, note "
                                            "FROM document_link")), (old_path, "c" * 64, t, "Beleg"))
        self.assertLessEqual({"document_tag", "document_akte", "document_reference", "document_fts"},
                             db.table_names())
        self.assertEqual(db.integrity_problems(), [])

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

    def test_money_columns_hold_whole_cents_only(self):
        a = self.account()
        f = self.import_file(a)
        for amount in (12.5, "12,50", "abc", b"1"):
            with self.subTest(amount=amount):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.tx(a, f, f"m{amount!r}", amount=amount)
                with self.assertRaises(sqlite3.IntegrityError):
                    self.db.execute("INSERT INTO balance_checkpoint (account_id, balance_date, balance_cents, source)"
                                    " VALUES (?, '2026-01-31', ?, 'manual')", (a, amount))
        self.tx(a, f, "ok", amount=-1234)
        self.assertEqual(tuple(self.db.query_one("SELECT typeof(amount_cents), sum(amount_cents) FROM bank_transaction")),
                         ("integer", -1234))
        cat = self.db.execute("INSERT INTO category (name, kind) VALUES ('K', 'expense')").lastrowid
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO category_rule (category_id, name, amount_min_cents) VALUES (?, 'r', 0.5)", (cat,))
        self.db.execute("INSERT INTO category_rule (category_id, name, amount_max_cents) VALUES (?, 'r', -100)", (cat,))

    def checkpoint(self, account_id, file_id, cents, day="2020-07-31", source="pdf"):
        return self.db.execute("INSERT INTO balance_checkpoint (account_id, balance_date, balance_cents, source, "
                               "import_file_id, statement_ref) VALUES (?, ?, ?, ?, ?, 'Auszug')",
                               (account_id, day, cents, source, file_id))

    def test_balances_of_several_files_for_one_day_are_all_kept(self):
        a = self.account()
        statement_7, statement_8 = self.import_file(a, "7" * 64), self.import_file(a, "8" * 64)
        self.checkpoint(a, statement_7, 351211)   # closing balance of statement 7 ...
        self.checkpoint(a, statement_8, 351211)   # ... is the opening balance of statement 8
        export_1, export_2 = self.import_file(a, "1" * 64), self.import_file(a, "2" * 64)
        self.checkpoint(a, export_1, 37178, "2026-11-27", "csv")  # two exports of the same day
        self.checkpoint(a, export_2, 37100, "2026-11-27", "csv")  # a differing value must be storable
        self.assertEqual(self.db.query_one("SELECT count(*) FROM balance_checkpoint")[0], 4)
        differing = self.db.query("SELECT balance_date FROM balance_checkpoint GROUP BY account_id, balance_date "
                                  "HAVING count(DISTINCT balance_cents) > 1")
        self.assertEqual([r[0] for r in differing], ["2026-11-27"], "the reconciliation can find the conflict")
        with self.assertRaises(sqlite3.IntegrityError):  # the same file twice for one day
            self.checkpoint(a, statement_8, 1)
        self.checkpoint(a, None, 5, source="manual")
        for file_id, source in ((None, "manual"), (statement_7, "manual"), (None, "pdf")):
            with self.subTest(file_id=file_id, source=source):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.checkpoint(a, file_id, 6, source=source)

    def test_value_date_may_be_missing_but_never_invalid(self):
        a = self.account()
        f = self.import_file(a)
        t = self.tx(a, f, "ohne valuta")
        self.assertIsNone(self.db.query_one("SELECT value_date FROM bank_transaction WHERE id = ?", (t,))[0])
        for bad in ("2026-02-30", "30.02.26", ""):
            with self.subTest(value_date=bad):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.db.execute("INSERT INTO bank_transaction (account_id, booking_date, value_date, amount_cents, "
                                    "source, import_file_id, dedup_key) VALUES (?, '2026-02-28', ?, 1, 'csv', ?, ?)",
                                    (a, bad, f, "v" + bad))
        with self.assertRaises(sqlite3.IntegrityError):
            self.tx(a, f, "")  # an empty dedup key would make every booking a duplicate

    def test_recategorising_by_rule_keeps_manual_assignments(self):
        a = self.account()
        f = self.import_file(a)
        by_rule, by_hand = self.tx(a, f, "k1"), self.tx(a, f, "k2")
        food = self.db.execute("INSERT INTO category (name, kind) VALUES ('Lebensmittel', 'expense')").lastrowid
        car = self.db.execute("INSERT INTO category (name, kind) VALUES ('Auto', 'expense')").lastrowid
        rule = self.db.execute("INSERT INTO category_rule (category_id, name, counterparty_pattern) "
                               "VALUES (?, 'Supermarkt', 'markt')", (food,)).lastrowid
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) "
                        "VALUES (?, ?, ?, 'rule')", (by_rule, food, rule))
        self.db.execute("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) "
                        "VALUES (?, ?, 'manual')", (by_hand, car))
        # the statement a categoriser runs for every booking a rule matches: a rule row lives next to the
        # manual one (PK transaction_id, assigned_by) and never touches it
        upsert = ("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) "
                  "VALUES (?, ?, ?, 'rule') ON CONFLICT (transaction_id, assigned_by) DO UPDATE SET "
                  "category_id = excluded.category_id, rule_id = excluded.rule_id, assigned_at = excluded.assigned_at")
        self.db.execute(upsert, (by_hand, food, rule))
        self.db.execute(upsert, (by_rule, food, rule))
        effective = ("SELECT category_id, assigned_by FROM transaction_category WHERE transaction_id = ? "
                     "ORDER BY assigned_by = 'manual' DESC LIMIT 1")  # manual wins
        self.assertEqual(tuple(self.db.query_one(effective, (by_hand,))), (car, "manual"))
        with self.assertRaises(sqlite3.IntegrityError):  # a category in use by hand cannot vanish
            self.db.execute("DELETE FROM category WHERE id = ?", (car,))
        with self.assertRaises(sqlite3.IntegrityError):  # nor can a booking with manual work attached
            self.db.execute("DELETE FROM bank_transaction WHERE id = ?", (by_hand,))
        self.db.execute("DELETE FROM category_rule WHERE id = ?", (rule,))  # its assignments go, to be re-evaluated
        self.assertEqual([tuple(r) for r in self.db.query("SELECT transaction_id, assigned_by FROM transaction_category")],
                         [(by_hand, "manual")])

    def test_accounts_and_files_with_bookings_cannot_be_deleted(self):
        a = self.account()
        f = self.import_file(a)
        self.tx(a, f, "k")
        for table, row_id in (("account", a), ("import_file", f)):
            with self.subTest(table=table):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.db.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))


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
            self.assertEqual(db.query_one("PRAGMA synchronous")[0], 2, "FULL: a commit is on disk")

    def test_failed_commit_leaves_no_transaction_open(self):
        with Database(self.tmp / "x.db") as db, Database(self.tmp / "x.db") as other:
            db.execute("CREATE TABLE p (id INTEGER PRIMARY KEY)")
            db.execute("CREATE TABLE c (p_id INTEGER REFERENCES p (id) DEFERRABLE INITIALLY DEFERRED)")
            with self.assertRaises(sqlite3.IntegrityError):
                with db.transaction():
                    db.execute("INSERT INTO c VALUES (99)")  # checked at COMMIT, which fails
            self.assertFalse(db.connection.in_transaction)
            with db.transaction():
                db.execute("INSERT INTO p VALUES (1)")
            self.assertEqual(other.query_one("SELECT count(*) FROM p")[0], 1, "the next transaction is committed")
            self.assertEqual(other.query_one("SELECT count(*) FROM c")[0], 0)

    def test_real_migrations_folder_is_consistent(self):
        shutil.copytree(DEFAULT_DIR, self.tmp / "m")
        with Database(self.tmp / "y.db") as db:
            runner = MigrationRunner(db, self.tmp / "m")
            self.assertTrue(runner.migrate())
            self.assertEqual(runner.pending(), [])


if __name__ == "__main__":
    unittest.main()
