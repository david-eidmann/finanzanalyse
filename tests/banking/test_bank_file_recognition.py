"""banking's entry point for other modules: BankFileRecognition says whether a file is one of its bank
files (importable or not) or none; ImportService.preview tells what the import would do and writes
nothing; InboxImport.import_one imports one file and removes it only once the archive holds it.
Invented files only."""
from pathlib import Path
from unittest import mock

from PIL import Image

from banking.bank_files import CAMT_HEADER, LEGACY_HEADER, camt_row, write_sparkasse
from banking.import_case import ImportCase
from banking.pdf.invented_statement import InventedStatement
from banking.pdf.statement_pdf_writer import StatementPdfWriter
from papierkram.banking.bank_file_error import BankFileError
from papierkram.banking.bank_file_recognition import BankFileRecognition
from papierkram.banking.bank_file_verdict import BankFileVerdict
from papierkram.banking.file_import_result import FileImportResult
from papierkram.banking.import_service import ImportService
from papierkram.banking.inbox_import import InboxImport

V = BankFileVerdict


def statement(path: Path) -> Path:
    s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
    s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE")
    return s.closing("31.08.2020", "87,50+").write(path)


def text_pdf(path: Path, *lines: str) -> Path:
    return StatementPdfWriter().write(path, [[(50, 50 + 20 * i, t) for i, t in enumerate(lines)]])


class BankFileRecognitionTest(ImportCase):
    def setUp(self):
        super().setUp()
        self.recognition = BankFileRecognition()

    def kind(self, path: Path) -> str:
        return self.recognition.of(path).kind

    def test_exports_and_statements_are_importable(self):
        camt = write_sparkasse(self.files / "umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-12,50")])
        verdict = self.recognition.of(camt)
        self.assertEqual((V.IMPORTABLE, "Sparkasse CSV-CAMT (17/18 Spalten)"), (verdict.kind, verdict.label))
        self.assertTrue(verdict.is_bank_file)
        self.assertEqual(V.IMPORTABLE, self.kind(statement(self.files / "Dokument_001.pdf")))
        # the name does not matter: an export saved as .txt is the same export
        txt = self.files / "export.txt"
        txt.write_bytes(camt.read_bytes())
        self.assertEqual(V.IMPORTABLE, self.kind(txt))

    def test_bank_files_banking_cannot_import(self):
        legacy = write_sparkasse(self.files / "alt.csv", LEGACY_HEADER, [])
        self.assertEqual(V.NOT_IMPORTABLE, self.kind(legacy))
        unknown = text_pdf(self.files / "neu.pdf", "Kontoauszug 3/2026 Seite 1 von 1", "Ganz andere Spalten")
        verdict = self.recognition.of(unknown)
        self.assertEqual(V.NOT_IMPORTABLE, verdict.kind)
        self.assertIn("unbekanntem Layout", verdict.reason)
        self.assertTrue(verdict.is_bank_file)

    def test_papers_and_other_files_are_no_bank_files(self):
        letter = text_pdf(self.files / "brief.pdf", "Beispielbank eG", "Sehr geehrter Herr Muster,",
                          "wir passen unsere Bedingungen an.")
        photo = self.files / "foto.png"
        Image.new("RGB", (20, 20), "white").save(photo)
        note = self.files / "notiz.txt"
        note.write_text("Termin beim Zahnarzt am Dienstag", encoding="utf-8")
        scan = self.files / "scan.pdf"
        Image.new("RGB", (30, 40), "white").save(scan, "PDF")
        for path in (letter, photo, note, scan):
            verdict = self.recognition.of(path)
            self.assertEqual(V.NO_BANK_FILE, verdict.kind, path.name)
            self.assertFalse(verdict.is_bank_file)

    def test_a_pdf_banking_cannot_read_is_no_bank_file_for_banking(self):
        broken = self.files / "kaputt.pdf"
        broken.write_bytes(b"%PDF-1.4\nkein echtes PDF")
        verdict = self.recognition.of(broken)
        self.assertEqual(V.NO_BANK_FILE, verdict.kind)
        self.assertIn("nicht lesbar", verdict.reason)


class PreviewAndImportOneTest(ImportCase):
    def test_preview_writes_nothing(self):
        camt = write_sparkasse(self.files / "umsatz.csv", CAMT_HEADER,
                               [camt_row("03.11.2026", "-12,50"), camt_row("04.11.2026", "-3,00")])
        service = ImportService(self.db, self.data_dir)
        result = service.preview(camt)
        self.assertEqual(FileImportResult.WOULD_IMPORT, result.status)
        self.assertEqual(2, result.rows)
        self.assertTrue(result.ok)
        self.assertFalse(result.stored)
        self.assertIn("umsatz.csv: würde importiert", result.lines()[0])
        self.assertEqual([], list(self.data_dir.bank.rglob("*")))
        self.assertEqual(0, self.db.query_one("SELECT COUNT(*) AS n FROM import_file")["n"])
        InboxImport.import_one(service, camt)
        again = write_sparkasse(self.files / "nochmal.csv", CAMT_HEADER,
                                [camt_row("03.11.2026", "-12,50"), camt_row("04.11.2026", "-3,00")])
        self.assertEqual(FileImportResult.KNOWN, service.preview(again).status)
        legacy = write_sparkasse(self.files / "alt.csv", LEGACY_HEADER, [])
        self.assertEqual(FileImportResult.REJECTED, service.preview(legacy).status)

    def test_import_one_removes_only_what_is_stored(self):
        service = ImportService(self.db, self.data_dir)
        camt = write_sparkasse(self.files / "umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-12,50")])
        self.assertEqual(FileImportResult.IMPORTED, InboxImport.import_one(service, camt).status)
        self.assertFalse(camt.exists())
        legacy = write_sparkasse(self.files / "alt.csv", LEGACY_HEADER, [])
        self.assertEqual(FileImportResult.REJECTED, InboxImport.import_one(service, legacy).status)
        self.assertTrue(legacy.exists())
        failing = write_sparkasse(self.files / "neu.csv", CAMT_HEADER, [camt_row("05.11.2026", "-1,00")])
        with mock.patch.object(ImportService, "import_file", side_effect=BankFileError("neu.csv: kaputt")):
            self.assertEqual(FileImportResult.REJECTED, InboxImport.import_one(service, failing).status)
        self.assertTrue(failing.exists())
