"""'papierkram eingang': one folder for everything. A bank file goes to the bank import and never to the
transcriber - an export, a statement PDF, and a look-alike that banking does not know (the intake's bank
rule refuses it); a document is archived over the API, one below lokal/ (any depth) or with a private name
locally; what neither side takes stays with its reason; the preview changes nothing; nothing leaves the
inbox before it is stored. The quick inbox is a temp folder named in the test's settings - never the
repo's inbox/. Invented data only."""
import json
from pathlib import Path
from unittest import mock

from banking.bank_files import CAMT_HEADER, LEGACY_HEADER, camt_row, write_sparkasse
from banking.pdf.invented_statement import InventedStatement
from documents.intake.intake_case import IntakeCase
from papierkram.banking.bank_file_error import BankFileError
from papierkram.banking.import_service import ImportService
from papierkram.documents.archive.document_store import DocumentStore

LOOK_ALIKE = ("Beispielbank eG", "Kontoauszug Nr. 7 vom 30.06.2026", "IBAN DE12 3456 7890 0000 1111 22",
              "Alter Kontostand 1.000,00 EUR", "Neuer Kontostand 900,00 EUR")


def statement(path: Path) -> Path:
    s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
    s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE")
    path.parent.mkdir(parents=True, exist_ok=True)
    return s.closing("31.08.2020", "87,50+").write(path)


class EingangCase(IntakeCase):
    def setUp(self):
        super().setUp()
        self.quick = self.tmp / "schnell"
        self.quick.mkdir()
        settings = self.data / "settings.toml"
        folder = str(self.quick).replace("\\", "/")
        settings.write_bytes(settings.read_bytes() + f'\n[eingang]\nordner = "{folder}"\n'.encode())

    def eingang(self, *argv, code: int = 0) -> dict:
        exit_code, out, err = self.cli("eingang", *argv, "--json")
        self.assertEqual(code, exit_code, out + err)
        return json.loads(out)

    @staticmethod
    def routes(data: dict) -> dict[str, str]:
        return {f["datei"].rsplit("/", 1)[-1]: f["weg"] for f in data["eingang"]["dateien"]}

    @staticmethod
    def reasons(data: dict) -> dict[str, str]:
        return {f["datei"].rsplit("/", 1)[-1]: f["grund"] or "" for f in data["eingang"]["dateien"]}

    def bookings(self) -> int:
        return self.rows("SELECT COUNT(*) FROM bank_transaction")[0][0]

    def quick_tree(self) -> dict[str, bytes]:
        return {p.relative_to(self.quick).as_posix(): p.read_bytes() for p in sorted(self.quick.rglob("*"))
                if p.is_file()}


class BankFilesNeverReachTheApiTest(EingangCase):
    def test_export_statement_and_look_alike(self):
        write_sparkasse(self.quick / "20261130-umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-12,50")])
        statement(self.quick / "Dokument_001.pdf")
        self.pdf(self.quick / "2026-10-31_Auszug.pdf", *LOOK_ALIKE)
        self.pdf(self.quick / "neu.pdf", "Kontoauszug 3/2026 Seite 1 von 1", "Ganz andere Spalten")
        preview = self.eingang("--dry-run", code=1)
        expected = {"20261130-umsatz.csv": "bank", "Dokument_001.pdf": "bank", "neu.pdf": "bank_bleibt",
                    "2026-10-31_Auszug.pdf": "bleibt"}
        self.assertEqual(expected, self.routes(preview))
        data = self.eingang(code=1)
        self.assertEqual(expected, self.routes(data))
        self.assertEqual([], self.api.requests, "no bank file reaches the transcriber")
        self.assertNotIn((None, False), self.create_calls, "not even an API transcriber was built")
        self.assertEqual(2, self.bookings())
        self.assertEqual({"2026-10-31_Auszug.pdf", "neu.pdf"}, set(self.quick_tree()))
        reasons = self.reasons(data)
        self.assertIn("sieht nach einem Kontoauszug aus", reasons["2026-10-31_Auszug.pdf"])
        self.assertIn("unbekanntem Layout", reasons["neu.pdf"])
        self.assertEqual([], self.store_files())

    def test_bank_files_in_every_drop_zone_and_lokal(self):
        self.zone.mkdir(parents=True)
        write_sparkasse(self.zone / "umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-1,00")])
        (self.quick / "lokal").mkdir()
        statement(self.quick / "lokal" / "Auszug.pdf")
        data = self.eingang()
        self.assertEqual({"umsatz.csv": "bank", "Auszug.pdf": "bank"}, self.routes(data))
        self.assertEqual([], self.api.requests)
        self.assertFalse((self.zone / "umsatz.csv").exists())
        self.assertEqual(2, self.bookings())

    def test_a_bank_file_the_import_refuses_stays_and_never_goes_to_the_archive(self):
        legacy = write_sparkasse(self.quick / "alt.csv", LEGACY_HEADER, [])
        failing = write_sparkasse(self.quick / "umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-1,00")])
        with mock.patch.object(ImportService, "import_file", side_effect=BankFileError("umsatz.csv: kaputt")):
            data = self.eingang(code=1)
        self.assertEqual({"alt.csv": "bank_bleibt", "umsatz.csv": "bank_bleibt"}, self.routes(data))
        self.assertTrue(legacy.exists() and failing.exists())
        self.assertEqual([], self.api.requests)
        self.assertEqual([], self.store_files())


class DocumentsTest(EingangCase):
    def test_documents_lokal_any_depth_private_names_and_the_drop_zones(self):
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'\n[privat]\nnur_lokal = ["Tilda"]\n')
        self.pdf(self.quick / "Rechnung_Strom.pdf", "Erfundene Rechnung")
        self.pdf(self.quick / "lokal" / "Familie" / "2024" / "Urkunde.pdf", "Erfundene Urkunde")
        self.pdf(self.quick / "Zeugnis_Tilda.pdf", "Erfundenes Zeugnis")
        self.pdf(self.data / "inbox" / "Brief_Bank.pdf", "Beispielbank eG", "Wir passen die Gebühren an.")
        self.pdf(self.zone / "Bescheid.pdf", "Erfundener Bescheid")
        data = self.eingang()
        self.assertEqual({"Rechnung_Strom.pdf": "archiv_api", "Urkunde.pdf": "archiv_lokal",
                          "Zeugnis_Tilda.pdf": "archiv_lokal", "Brief_Bank.pdf": "archiv_api",
                          "Bescheid.pdf": "archiv_api"}, self.routes(data))
        self.assertEqual(["Bescheid.pdf", "Brief_Bank.pdf", "Rechnung_Strom.pdf"], sorted(self.api_names()))
        self.assertEqual({}, self.quick_tree(), "every stored file left the quick inbox")
        self.assertFalse((self.data / "inbox" / "Brief_Bank.pdf").exists())
        self.assertEqual(5, len(self.indexed()))
        self.assertTrue((self.quick / "lokal" / "Familie" / "2024").is_dir(), "folders stay")

    def test_unknown_files_stay_with_their_reason_and_subfolders_are_named(self):
        self.put(self.quick / "programm.exe", b"MZ erfunden")          # left out on purpose: no failure
        self.put(self.quick / "scan.tif", b"II*-erfunden")          # a type nobody reads here: a failure
        self.put(self.quick / "Ordner" / "x.pdf", b"%PDF-1.4 erfunden")
        data = self.eingang(code=1)
        self.assertEqual({"programm.exe": "bleibt", "scan.tif": "bleibt"}, self.routes(data))
        self.assertIn("keine Unterlage", self.reasons(data)["programm.exe"])
        self.assertTrue(self.reasons(data)["scan.tif"])
        self.assertEqual({"programm.exe", "scan.tif", "Ordner/x.pdf"}, set(self.quick_tree()))
        code, out, err = self.cli("eingang", "--dry-run")
        self.assertIn("Ordner/: Unterordner werden nicht gelesen", out)
        self.assertIn("bleibt liegen (2):", out)

    def test_preview_changes_nothing(self):
        write_sparkasse(self.quick / "umsatz.csv", CAMT_HEADER, [camt_row("03.11.2026", "-12,50")])
        self.pdf(self.quick / "Rechnung.pdf", "Erfundene Rechnung")
        self.pdf(self.quick / "lokal" / "Urkunde.pdf", "Erfundene Urkunde")
        before_quick, before_data = self.quick_tree(), self.tree()
        code, out, err = self.cli("eingang", "--dry-run")
        self.assertEqual(0, code, out + err)
        self.assertEqual(before_quick, self.quick_tree())
        self.assertEqual(before_data, self.tree())
        self.assertEqual(0, self.bookings())
        self.assertEqual([], self.api.requests)
        self.assertIn("Vorschau, nichts geändert", out)
        self.assertIn("Bankimport (1):", out)
        self.assertIn("schnell/umsatz.csv - Sparkasse CSV-CAMT (17/18 Spalten), 1 Buchungen", out)
        self.assertIn("ins Archiv über die API (1, geschätzt", out)
        self.assertIn("ins Archiv ohne API (lokal) (1):", out)

    def test_nothing_leaves_the_inbox_before_it_is_stored(self):
        rechnung = self.pdf(self.quick / "Rechnung.pdf", "Erfundene Rechnung")
        with mock.patch.object(DocumentStore, "add", side_effect=OSError(28, "Datenträger voll")):
            data = self.eingang(code=1)
        self.assertEqual({"Rechnung.pdf": "bleibt"}, self.routes(data))
        self.assertTrue(rechnung.exists())
        self.assertEqual([], self.store_files())
        self.assertIn("Datenträger voll", self.reasons(data)["Rechnung.pdf"])
        self.eingang(code=1)        # the paid transcript is not sent again on its own
        self.assertTrue(rechnung.exists())
        data = self.eingang("--nochmal")
        self.assertEqual({"Rechnung.pdf": "archiv_api"}, self.routes(data))
        self.assertFalse(rechnung.exists())


class NoQuickInboxTest(IntakeCase):
    def test_a_data_dir_without_setting_reads_only_its_own_drop_zones(self):
        self.pdf(self.zone / "Bescheid.pdf", "Erfundener Bescheid")
        code, out, err = self.cli("eingang", "--dry-run")
        self.assertEqual(0, code, out + err)
        self.assertIn("kein Eingang inbox/ ([eingang] ordner)", out)
        self.assertIn("ins Archiv über die API (1", out)
