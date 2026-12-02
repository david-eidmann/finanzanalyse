"""0203 on a database that already holds an indexed document with origins and an entry of the list
'nicht aufgenommen': every row is kept, the new chunk columns have their defaults, kind 'scan' is allowed."""
import shutil
import sqlite3

from papierkram.db.database import Database
from papierkram.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase

MIGRATION = "0203_documents_scan_chunk.sql"
SHA = "ab" * 32


class Migration0203Test(TempDirTestCase):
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
        x = self.db.execute
        x("INSERT INTO document (sha256, path, sidecar_sha256, original_name, received_on, sender, title, summary, "
          "deadline_text, action, size_bytes, transcription_source, transcription_model, prompt_version, "
          "transcribed_on, input_tokens, output_tokens) VALUES (?, 'dokumente/2026/a.pdf', ?, 'a.pdf', '2026-12-01', "
          "'', 'Brief', '', '', '', 10, 'lokal', '', 0, '2026-12-01', 0, 0)", (SHA, "cd" * 32))
        x("INSERT INTO document_origin (sha256, position, kind, sender, subject, attachment, message_key, mail_id) "
          "VALUES (?, 1, 'mail', 'a@b.example', 'Betreff', 'r.pdf', 'm1@example', 7)", (SHA,))
        x("INSERT INTO document_origin (sha256, position, kind, path, modified_at) "
          "VALUES (?, 2, 'datei', 'C:/x/a.pdf', '2026-01-02T03:04:05')", (SHA,))
        x("INSERT INTO document_not_filed (id, source_key, name, file_type, kind, reason, reason_text, origin_kind, "
          "path, first_seen, last_seen, tries) VALUES (5, 'datei:c:\\x\\b.xlsx', 'b.xlsx', '.xlsx', 'gescheitert', "
          "'fehler', 'kaputt', 'datei', 'C:/x/b.xlsx', '2026-11-01', '2026-11-02', 2)")
        self.before = {t: [tuple(r) for r in self.db.query(f"SELECT * FROM {t} ORDER BY 1, 2")]
                       for t in ("document_origin", "document_not_filed")}
        shutil.copy(DEFAULT_DIR / MIGRATION, self.mdir / MIGRATION)
        MigrationRunner(self.db, self.mdir).migrate()

    def test_rows_kept_and_defaults(self):
        for table, rows in self.before.items():
            self.assertEqual([tuple(r) for r in self.db.query(f"SELECT * FROM {table} ORDER BY 1, 2")], rows, table)
        row = self.db.query_one("SELECT chunk, chunk_text, chunk_open, scan_note FROM document")
        self.assertEqual(tuple(row), ("", "", 0, ""))
        indexes = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertTrue({"ix_document_origin_message", "ix_document_not_filed_sha", "ix_document_not_filed_reason",
                         "ix_document_chunk"} <= indexes)

    def test_scan_kind_allowed_and_rules_checked(self):
        self.db.execute("INSERT INTO document_origin (sha256, position, kind, path, attachment) "
                        "VALUES (?, 3, 'scan', 'Scan1.pdf', '3-5')", (SHA,))
        self.db.execute("DELETE FROM document WHERE sha256 = ?", (SHA,))
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document_origin")["n"], 0, "cascade kept")
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO document_origin (sha256, position, kind) VALUES (?, 1, 'post')", (SHA,))
