"""0204 on a database at 0203 that already holds an indexed document: the row is kept, the classification
columns have their defaults, the constraints hold."""
import shutil
import sqlite3

from papierkram.db.database import Database
from papierkram.db.migration_runner import DEFAULT_DIR, MigrationRunner
from support.scratch_dirs import TempDirTestCase

MIGRATION = "0204_documents_classification.sql"
SHA = "ab" * 32
INSERT = ("INSERT INTO document (sha256, path, sidecar_sha256, original_name, received_on, sender, title, summary, "
          "deadline_text, action, size_bytes, transcription_source, transcription_model, prompt_version, "
          "transcribed_on, input_tokens, output_tokens{cols}) VALUES (?, ?, ?, 'a.pdf', '2026-12-01', '', 'Brief', '', "
          "'', '', 10, 'lokal', '', 0, '2026-12-01', 0, 0{vals})")


class Migration0204Test(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.mdir = self.tmp / "migrations"
        self.mdir.mkdir()
        for f in DEFAULT_DIR.glob("*.sql"):
            if f.name < MIGRATION:
                shutil.copy(f, self.mdir / f.name)
        self.db = Database(self.tmp / "t.db")
        self.addCleanup(self.db.close)
        MigrationRunner(self.db, self.mdir).migrate()
        self.db.execute(INSERT.format(cols="", vals=""), (SHA, "dokumente/2026/a.pdf", "cd" * 32))
        columns = {r["name"] for r in self.db.query("PRAGMA table_info(document)")}
        self.assertNotIn("importance", columns)
        shutil.copy(DEFAULT_DIR / MIGRATION, self.mdir / MIGRATION)
        MigrationRunner(self.db, self.mdir).migrate()

    def test_row_kept_with_defaults(self):
        row = self.db.query_one("SELECT sha256, title, importance, category, subcategory, classification_source, "
                                "classification_hand FROM document")
        self.assertEqual(tuple(row), (SHA, "Brief", None, "", "", "", ""))
        indexes = {r["name"] for r in self.db.query("SELECT name FROM sqlite_master WHERE type = 'index'")}
        self.assertTrue({"ix_document_importance", "ix_document_category"} <= indexes)

    def test_values_can_be_stored(self):
        self.db.execute(INSERT.format(cols=", importance, category, subcategory, classification_source, "
                                           "classification_hand", vals=", 8, 'steuer', 'lohnsteuer', 'api', "
                                                                       "'wichtigkeit'"),
                        ("cd" * 32, "dokumente/2026/b.pdf", "ef" * 32))
        row = self.db.query_one("SELECT importance, category, classification_hand FROM document WHERE sha256 = ?",
                                ("cd" * 32,))
        self.assertEqual(tuple(row), (8, "steuer", "wichtigkeit"))

    def test_constraints_hold(self):
        for column, value in (("importance", "0"), ("importance", "11"), ("importance", "'abc'"),
                              ("classification_source", "'hand'")):
            with self.subTest(column=column, value=value), self.assertRaises(sqlite3.IntegrityError):
                self.db.execute(f"UPDATE document SET {column} = {value} WHERE sha256 = ?", (SHA,))
