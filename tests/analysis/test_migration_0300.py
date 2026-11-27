import shutil
import sqlite3

from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase

MIGRATION = "0300_analysis_categories.sql"


class Migration0300Test(TempDirTestCase):
    """0300 on a database that already holds categories, rules and both kinds of assignments"""

    def setUp(self):
        super().setUp()
        self.mdir = self.tmp / "migrations"
        self.mdir.mkdir()
        for f in DEFAULT_DIR.glob("*.sql"):
            if f.name != MIGRATION:
                shutil.copy(f, self.mdir / f.name)
        self.db = Database(self.tmp / "t.db")
        self.addCleanup(self.db.close)
        MigrationRunner(self.db, self.mdir).migrate()
        self._fill()
        shutil.copy(DEFAULT_DIR / MIGRATION, self.mdir / MIGRATION)
        MigrationRunner(self.db, self.mdir).migrate()

    def _fill(self):
        x = self.db.execute
        x("INSERT INTO account (id, bank, account_number, kind, name, storage_key) "
          "VALUES (1, 'Musterbank', '1', 'giro', 'Giro', 'm/1')")
        for i in (1, 2, 3):
            x("INSERT INTO bank_transaction (id, account_id, booking_date, amount_cents, source, dedup_key) "
              "VALUES (?, 1, '2026-01-0' || ?, -100, 'manual', ?)", (i, i, f"k{i}"))
        x("INSERT INTO category (id, name, kind) VALUES (10, 'Lebensmittel', 'expense')")
        x("INSERT INTO category (id, name, parent_id, kind) VALUES (11, 'Bäcker', 10, 'expense')")
        x("INSERT INTO category_rule (id, category_id, name, priority, counterparty_pattern) "
          "VALUES (20, 11, 'Backstube', 5, 'backstube')")
        x("INSERT INTO category_rule (id, category_id, name, amount_max_cents) VALUES (21, 10, 'Backstube', -1)")
        x("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) "
          "VALUES (1, 11, 20, 'rule')")
        x("INSERT INTO transaction_category (transaction_id, category_id, rule_id, assigned_by) "
          "VALUES (2, 10, 21, 'rule')")
        x("INSERT INTO transaction_category (transaction_id, category_id, assigned_by) VALUES (1, 10, 'manual')")

    def test_rows_survive_and_names_become_unique(self):
        rules = [tuple(r) for r in self.db.query(
            "SELECT id, category_id, name, priority, counterparty_pattern, amount_max_cents FROM category_rule "
            "ORDER BY id")]
        self.assertEqual(rules, [(20, 11, "Backstube", 5, "backstube", None), (21, 10, "Backstube (#21)", 100, None, -1)])
        rows = [tuple(r) for r in self.db.query(
            "SELECT transaction_id, category_id, rule_id, assigned_by FROM transaction_category ORDER BY 1, 4")]
        self.assertEqual(rows, [(1, 10, None, "manual"), (1, 11, 20, "rule"), (2, 10, 21, "rule")])
        cat = self.db.query_one("SELECT path, role, fixed, insurance_kind FROM category WHERE id = 11")
        self.assertEqual(tuple(cat), (None, None, 0, None))
        self.assertEqual(self.db.query("PRAGMA foreign_key_check"), [])

    def test_structural_rule_allowed_empty_rule_refused(self):
        for column in ("account_kind", "own_account_kind", "via_pattern"):
            self.db.execute(f"INSERT INTO category_rule (category_id, name, {column}) VALUES (10, ?, 'x')",
                            (f"nur {column}",))
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO category_rule (category_id, name, direction) VALUES (10, 'leer', 'debit')")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO category_rule (category_id, name, via_pattern) VALUES (10, 'Backstube', 'x')")

    def test_constraints_kept(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO category_rule (category_id, name, amount_min_cents, amount_max_cents) "
                            "VALUES (10, 'falsch', 5, 1)")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO category_rule (category_id, name, via_pattern) VALUES (99, 'ohne', 'x')")
        self.db.execute("DELETE FROM category_rule WHERE id = 20")  # cascades to its rule assignment
        self.assertEqual([tuple(r) for r in self.db.query(
            "SELECT transaction_id, assigned_by FROM transaction_category WHERE transaction_id = 1")],
            [(1, "manual")])
        indexes = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertTrue({"ix_category_rule_priority", "ux_category_rule_name", "ux_category_path"} <= indexes)

    def test_category_columns_and_finding_decision(self):
        self.db.execute("UPDATE category SET path = 'Lebensmittel', role = 'lebensmittel', fixed = 1 WHERE id = 10")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE category SET path = 'Lebensmittel' WHERE id = 11")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("UPDATE category SET fixed = 2 WHERE id = 11")
        self.db.execute("INSERT INTO finding_decision (finding_key, decision, note) VALUES ('abo:x', 'gewollt', 'ok')")
        self.assertIsNotNone(self.db.query_one("SELECT decided_at FROM finding_decision")["decided_at"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO finding_decision (finding_key, decision) VALUES ('b', 'vielleicht')")
