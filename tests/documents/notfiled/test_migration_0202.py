"""Migration 0202: the remembered cut-off calls of 0201 (document_truncated_call) become paid failures
of reason 'abgeschnitten' - no paid call is forgotten - and the old table is gone. Invented data."""
import shutil

from finanzanalyse.db.database import Database
from finanzanalyse.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase


class Migration0202Test(TempDirTestCase):
    def test_truncated_calls_become_paid_failures(self):
        old = self.tmp / "bis_0201"
        old.mkdir()
        for sql in DEFAULT_DIR.glob("*.sql"):
            if sql.name < "0202":
                shutil.copy(sql, old / sql.name)
        db = Database(self.tmp / "alt.db")
        self.addCleanup(db.close)
        MigrationRunner(db, old).migrate()
        db.execute("INSERT INTO document_truncated_call (sha256, max_tokens, output_tokens, cost_usd, failed_at) "
                   "VALUES (?, 64000, 64000, '0.9900', '2026-10-01')", ("a" * 64,))
        db.execute("INSERT INTO document_truncated_call (sha256, max_tokens, output_tokens, cost_usd, failed_at) "
                   "VALUES (?, 32000, 32000, NULL, '2026-10-02')", ("b" * 64,))
        applied = MigrationRunner(db).migrate()
        self.assertIn("0202_documents_not_filed.sql", [m.filename for m in applied])
        rows = [tuple(r) for r in db.query("SELECT sha256, reason, max_tokens, calls, cost_usd, first_failed, "
                                           "last_failed FROM document_paid_failure ORDER BY sha256")]
        self.assertEqual(rows, [("a" * 64, "abgeschnitten", 64000, 1, "0.9900", "2026-10-01", "2026-10-01"),
                                ("b" * 64, "abgeschnitten", 32000, 1, None, "2026-10-02", "2026-10-02")])
        self.assertNotIn("document_truncated_call", db.table_names())
        self.assertIn("document_not_filed", db.table_names())
        self.assertEqual(db.integrity_problems(), [])


if __name__ == "__main__":
    import unittest
    unittest.main()
