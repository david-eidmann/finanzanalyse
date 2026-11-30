"""Files of a locally read type (xlsx, html, csv ...) through the whole intake: archived unchanged with the
local text as transcript and ONE header-only API call (cost recorded), --lokal without any call, bank
exports refused before any call (also saved as a spreadsheet), a paid failure not sent twice, the type
table in the folder walk, the preview estimate, and 'dokumente transkribieren'. Invented data."""
import json
from pathlib import Path

from banking.bank_files import CAMT_HEADER, camt_row, write_sparkasse
from documents.intake.intake_case import IntakeCase
from documents.localtext.office_package_builder import OfficePackageBuilder
from finanzanalyse.documents.transcription.errors import TranscriptionRefusedError
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage

STYLES = '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"/>'
INVOICE_ROWS = [("Posten", "Menge", "Preis"), ("Erfundene Beratung", "2", "120"), ("Erfundene Fahrt", "1", "35")]
LETTER = ("<html><head><title>Erfundener Brief</title></head><body><h1>Erfundene Versicherung AG</h1>"
          + "<p>Sehr geehrter Gunnar, wir bestätigen die erfundene Änderung Ihres Vertrags zum 01.01.2027. "
            "Der neue Beitrag beträgt 12,34 Euro im Monat. Bitte prüfen Sie die Angaben.</p>" * 3
          + "</body></html>")
DECORATION = "<html><body><p>Logo</p></body></html>"


def xlsx(path: Path, rows) -> Path:
    """a one-sheet workbook with the rows as inline strings"""
    def cell(r, c, value):
        return f'<c r="{chr(65 + c)}{r}" t="inlineStr"><is><t>{value}</t></is></c>'
    data = "".join(f'<row r="{r}">' + "".join(cell(r, c, v) for c, v in enumerate(row) if v) + "</row>"
                   for r, row in enumerate(rows, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    return OfficePackageBuilder.xlsx(path, [("Tabelle1", data)], [], STYLES)


class LocalTypesCase(IntakeCase):
    def export_csv(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        return write_sparkasse(path, CAMT_HEADER, [camt_row("01.08.2026", "-1,00"), camt_row("02.08.2026", "-2,00")])

    def export_xlsx(self, path: Path) -> Path:
        """the same export saved as a spreadsheet: only its table can tell"""
        lines = self.export_csv(self.tmp / "tmp_export.csv").read_bytes().decode("cp1252").splitlines()
        return xlsx(path, [[c.strip('"') for c in line.split(";")] for line in lines])

    def stored(self, source_bytes: bytes):
        doc = self.store.find(self.sha(source_bytes))
        self.assertIsNotNone(doc)
        return doc


class ArchivedTest(LocalTypesCase):
    def test_drop_zone_xlsx_and_html_are_stored_with_their_local_text_and_one_header_call(self):
        sheet = xlsx(self.zone / "rechnung.xlsx", INVOICE_ROWS)
        page = self.drop("brief.html", LETTER)
        originals = {p.name: p.read_bytes() for p in (sheet, page)}
        out = self.run_ok("dokumente", "intake")
        self.assertEqual(sorted(self.api_names()), ["brief.html", "rechnung.xlsx"], "ONE call per file")
        self.assertIn("lokal gelesen, nur der Kopf über die API", out)
        for request in self.api.requests:
            self.assertIsNotNone(request.extracted, "header-only: the text, never the bytes")
            doc = self.stored(originals[request.file_name])
            self.assertEqual(doc.original_path.read_bytes(), originals[request.file_name])
            self.assertEqual(doc.original_path.suffix, Path(request.file_name).suffix)
            self.assertEqual(doc.text, request.extracted.text, "the transcript is the local text")
            info = doc.header.transkription
            self.assertEqual(info.quelle, "api")
            self.assertGreater(info.kosten_usd, 0, "the cost is recorded")
        self.assertIn("Erfundene Beratung", self.stored(originals["rechnung.xlsx"]).text)
        self.assertEqual(list(self.zone.glob("*.*")), [], "the drop zone is emptied")

    def test_lokal_stores_without_any_api_call(self):
        sheet = xlsx(self.local_zone / "rechnung.xlsx", INVOICE_ROWS)
        data = sheet.read_bytes()
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.api.requests, [])
        self.assertEqual([r.file_name for r in self.local.requests], ["rechnung.xlsx"])
        doc = self.stored(data)
        self.assertTrue(doc.header.nur_lokal)
        self.assertIn("Erfundene Beratung", doc.text)


class BankTest(LocalTypesCase):
    def test_exports_are_refused_before_any_call_and_lokal_stores_them(self):
        self.export_csv(self.zone / "umsaetze_august.csv")
        self.export_xlsx(self.zone / "august.xlsx")
        xlsx(self.zone / "haushalt.xlsx", [("Buchungstag", "Verwendungszweck", "Betrag"),
                                           ("01.03.2026", "Erfundene Miete", "-500")])
        for argv in (("--dry-run", "--json"), ("--json",)):
            with self.subTest(run=argv):
                code, out, _ = self.finanz("dokumente", "intake", *argv)
                self.assertEqual(code, 1)
                files = json.loads(out)["dateien"]
                self.assertEqual([f["kontoauszug_abgelehnt"] for f in files], [True, True, True], out)
                self.assertTrue(all("nur mit --lokal ablegen" in f["grund"] for f in files))
                self.assertEqual(self.api.requests, [], "nothing ever reaches the API")
        listed = self.rows("SELECT name, reason FROM document_not_filed ORDER BY name")
        self.assertEqual(listed, [("august.xlsx", "bankunterlage"), ("haushalt.xlsx", "bankunterlage"),
                                  ("umsaetze_august.csv", "bankunterlage")])
        preview, _ = self.run_fails("dokumente", "intake", "--dry-run")
        self.assertIn("als Kontoauszug abgelehnt (nie an die API): 3", preview)
        self.run_ok("dokumente", "intake", "--lokal")
        self.assertEqual(self.api.requests, [])
        self.assertEqual(len(self.local.requests), 3)
        self.assertEqual(len(self.indexed()), 3)


class PaidFailureTest(LocalTypesCase):
    def test_a_failed_header_call_is_not_paid_twice(self):
        data = xlsx(self.zone / "rechnung.xlsx", INVOICE_ROWS).read_bytes()
        self.api.results["rechnung.xlsx"] = TranscriptionRefusedError("rechnung.xlsx: abgelehnt").with_usage(
            TranscriptionUsage("claude-sonnet-5-5", 5000, 300))
        self.run_fails("dokumente", "intake")
        self.assertEqual(len(self.api.requests), 1)
        out, _ = self.run_fails("dokumente", "intake")
        self.assertEqual(len(self.api.requests), 1, "remembered: not sent again")
        self.assertIn("schon einmal an die API geschickt und bezahlt", out)
        del self.api.results["rechnung.xlsx"]
        self.run_ok("dokumente", "intake", "--nochmal")
        self.assertEqual(len(self.api.requests), 2)
        self.stored(data)


class FolderTest(LocalTypesCase):
    def test_the_type_table_decides_in_a_folder_walk(self):
        self.put(self.outside / "skript.py", "print(1)\n")
        self.put(self.outside / "brief.rtf", r"{\rtf1 erfunden}")
        self.put(self.outside / "newsletter.html", DECORATION)
        self.pdf(self.outside / "brief.pdf", "Erfundener Brief an Gunnar")
        out = self.run_ok("dokumente", "intake", str(self.outside))     # left out: exit 0 ...
        self.assertIn("1 Datei(en) bewusst ausgelassen (keine Unterlage): .py 1", out)
        self.assertRegex(out, r"ausgelassen .*newsletter\.html")       # ... the decoration page: no failure
        rows = {r[0]: r[1:] for r in self.rows("SELECT name, kind, reason, reason_text FROM document_not_filed")}
        self.assertEqual(rows["skript.py"][:2], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(rows["newsletter.html"][:2], ("ausgelassen", "keine_unterlage"))
        self.assertEqual(rows["brief.rtf"][:2], ("gescheitert", "dateityp"))
        self.assertIn("in Word oder LibreOffice als .docx oder PDF speichern", rows["brief.rtf"][2])
        self.assertEqual(self.api_names(), ["brief.pdf"], "the decoration page is never sent")
        self.drop("hilfe.py", "print(2)\n")             # the drop zone: the planner says the same
        out = self.run_ok("dokumente", "intake")
        self.assertIn("1 bewusst ausgelassen (keine Unterlage)", out)
        self.assertEqual(self.rows("SELECT kind, reason FROM document_not_filed WHERE name = 'hilfe.py'"),
                         [("ausgelassen", "keine_unterlage")])


class PreviewTest(LocalTypesCase):
    def test_the_preview_estimates_the_header_call_and_sends_nothing(self):
        xlsx(self.zone / "rechnung.xlsx", INVOICE_ROWS)
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual(code, 0, out)
        file = json.loads(out)["dateien"][0]
        self.assertEqual((file["vorschau"], file["typ"], file["abschrift"], file["nur_kopf_api"]),
                         ("neu", "xlsx", "lokal", True))
        self.assertGreater(float(file["geschaetzt_usd"]), 0)
        text = self.run_ok("dokumente", "intake", "--dry-run")
        self.assertIn("davon 1 lokal gelesen, nur der Kopf über die API", text)
        self.assertIn("(xlsx, ", text)
        self.assertEqual(self.api.requests, [])
        self.assertEqual(self.create_calls, [])


class RetranscribeTest(LocalTypesCase):
    def test_an_archived_sheet_is_read_again_and_a_bank_one_is_refused(self):
        data = xlsx(self.zone / "rechnung.xlsx", INVOICE_ROWS).read_bytes()
        self.run_ok("dokumente", "intake")
        sha = self.sha(data)
        self.run_ok("dokumente", "transkribieren", sha[:8])
        self.assertEqual(len(self.api.requests), 2)
        self.assertIsNotNone(self.api.requests[-1].extracted)
        self.assertIn("Erfundene Beratung", self.sidecar(sha).text)

        bank = self.export_xlsx(self.local_zone / "august.xlsx").read_bytes()
        self.run_ok("dokumente", "intake")
        code, out, err = self.finanz("dokumente", "transkribieren", self.sha(bank)[:8], "--api-erlauben")
        self.assertNotEqual(code, 0)
        self.assertIn("Bankexport als Tabelle", out + err)
        self.assertEqual(len(self.api.requests), 2, "nothing sent")
