"""Test base for the archive: an initialised data dir below the temp dir, an AppContext on it and
helpers to put invented documents into the store (never the real daten/)."""
import datetime as dt
import hashlib
import io

from finanzanalyse.app_context import AppContext
from finanzanalyse.cli.output import Output
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.archive.archive_index import ArchiveIndex
from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.archive.document_header import DocumentHeader
from finanzanalyse.documents.archive.document_store import DocumentStore
from finanzanalyse.documents.archive.reference import Reference
from finanzanalyse.documents.archive.transcription_info import TranscriptionInfo
from support.cli_case import CliCase

TODAY = dt.date(2026, 11, 29)


def info(**kw) -> TranscriptionInfo:
    values = dict(quelle="api", modell="claude-sonnet-5-5", prompt_version=1, datum=TODAY,
                  input_tokens=1200, output_tokens=800)
    values.update(kw)
    return TranscriptionInfo(**values)


def header_for(content: bytes, **kw) -> DocumentHeader:
    values = dict(id=hashlib.sha256(content).hexdigest(), original="Scan_0001.pdf", eingang=TODAY,
                  transkription=info())
    values.update(kw)
    return DocumentHeader(**values)


def full_header(content: bytes) -> DocumentHeader:
    return header_for(
        content, datum=dt.date(2026, 11, 14), absender="Beispielwerke GmbH", titel="Jahresabrechnung Strom 2026",
        zusammenfassung="Abrechnung für 2026. Nachzahlung fällig.", tags=("rechnung", "ausstehend", "haus"),
        akten=("haus/beispiel_strom",), betrag_cent=12345, faellig=dt.date(2026, 12, 1),
        frist=dt.date(2026, 12, 15), frist_text="Widerspruch bis 15.12.2026", handlungsbedarf="Abschlag prüfen",
        referenzen=(Reference("Kundennummer", "K-000123"), Reference("Rechnungsnummer", "R 42/2026")),
        seiten=3, nur_lokal=True, transkription=info(stand={"titel": "1a2b3c4d5e6f"}))


class ArchiveCase(CliCase):
    def setUp(self):
        super().setUp()
        code, _, err = self.finanz("init")
        self.assertEqual(code, 0, err)
        self.out = io.StringIO()
        self.ctx = AppContext(DataDir(self.data), Output(self.out, io.StringIO()), key_backend=self.keyring)
        self.addCleanup(self.ctx.close)
        self.store = DocumentStore(self.ctx.data_dir)
        self.sources = self.tmp / "quelle"
        self.sources.mkdir()

    @property
    def db(self):
        return self.ctx.database

    @property
    def repo(self) -> ArchiveRepository:
        return ArchiveRepository(self.db)

    def index(self) -> ArchiveIndex:
        return ArchiveIndex(self.ctx)

    def source(self, content: bytes, name: str = "Scan_0001.pdf"):
        path = self.sources / name
        path.write_bytes(content)
        return path

    def put(self, content: bytes, slug: str = "beispiel-dokument", text: str = "Text des Dokuments.",
            name: str = "Scan_0001.pdf", **header_kw):
        """store an invented document through DocumentStore.add"""
        return self.store.add(self.source(content, name), header_for(content, original=name, **header_kw), text, slug)

    def table_dump(self) -> dict:
        """every archive index table, ordered, without indexed_at (compare refresh with rebuild)"""
        cols = [r["name"] for r in self.db.query("PRAGMA table_info(document)") if r["name"] != "indexed_at"]
        return {
            "document": [tuple(r) for r in self.db.query(f"SELECT {', '.join(cols)} FROM document ORDER BY sha256")],
            "tag": [tuple(r) for r in self.db.query("SELECT * FROM document_tag ORDER BY sha256, tag_key")],
            "akte": [tuple(r) for r in self.db.query("SELECT * FROM document_akte ORDER BY sha256, akte_key")],
            "ref": [tuple(r) for r in self.db.query("SELECT * FROM document_reference ORDER BY sha256, position")],
            "origin": [tuple(r) for r in self.db.query("SELECT * FROM document_origin ORDER BY sha256, position")],
            "distinct": [tuple(r) for r in self.db.query(
                "SELECT * FROM document_distinct ORDER BY sha256, other_sha256")],
            "fts": [tuple(r) for r in self.db.query(
                "SELECT sha256, title, sender, summary, tags, refs, body FROM document_fts ORDER BY sha256")],
            "link": [tuple(r) for r in self.db.query("SELECT id, document_path, document_sha256 FROM document_link ORDER BY id")],
        }

    def booking(self) -> int:
        """an invented booking to link documents to"""
        account = self.db.execute("INSERT INTO account (bank, account_number, kind, name, storage_key) "
                                  "VALUES ('Testbank', '4711', 'giro', 'Test', 'testbank/4711')").lastrowid
        file_id = self.db.execute(
            "INSERT INTO import_file (sha256, account_id, format, original_name, stored_path, size_bytes, row_count)"
            " VALUES (?, ?, 'test_csv', 'x.csv', 'bank/testbank/x.csv', 10, 1)", ("a" * 64, account)).lastrowid
        return self.db.execute(
            "INSERT INTO bank_transaction (account_id, booking_date, amount_cents, source, import_file_id, dedup_key)"
            " VALUES (?, '2026-11-20', -12345, 'csv', ?, 'k1')", (account, file_id)).lastrowid
