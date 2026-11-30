"""csv, html, xml, ics, pkpass: the text is complete and in order (invented content)."""
import json

from finanzanalyse.documents.localtext.csv_reader import CsvReader
from finanzanalyse.documents.localtext.html_reader import HtmlReader
from finanzanalyse.documents.localtext.ics_reader import IcsReader
from finanzanalyse.documents.localtext.pkpass_reader import PkpassReader
from finanzanalyse.documents.localtext.xml_reader import XmlReader
from finanzanalyse.documents.transcription.errors import NotPaperworkError, UnreadableDocumentError
from support.scratch_dirs import TempDirTestCase

from .office_package_builder import OfficePackageBuilder as B


class CsvReaderTest(TempDirTestCase):
    def test_semicolon_and_windows_1252(self):
        path = self.tmp / "liste.csv"
        path.write_bytes("Name;Betrag\r\nMüller, Anna;12,50\r\nGrün;3,00\r\n".encode("cp1252"))
        result = CsvReader().read(path)
        self.assertEqual(result.text, "| Name | Betrag |\n| --- | --- |\n| Müller, Anna | 12,50 |\n| Grün | 3,00 |\n")
        self.assertEqual(result.table_heads[0][0], ("Name", "Betrag"))
        self.assertIsNone(result.parts)


class HtmlReaderTest(TempDirTestCase):
    def test_visible_text_layout_and_data_tables(self):
        long_text = "Sehr geehrter Herr Muster, hiermit bestätigen wir Ihre Bestellung. " * 4
        page = ("<html><head><title>Bestellung</title><style>p{color:red}</style></head><body>"
                "<script>var geheim = 1;</script><table><tr><td><p>" + long_text + "</p>"
                "<table><tr><th>Artikel</th><th>Preis</th></tr><tr><td>Tee</td><td>3,50</td></tr></table>"
                "</td></tr></table><div style='display:none'>versteckt</div><p>Ende<br>Zeile</p></body></html>")
        path = self.tmp / "m.html"
        path.write_text(page, encoding="utf-8")
        result = HtmlReader().read(path)
        text = result.text
        self.assertTrue(text.startswith("# Bestellung"))
        for hidden in ("geheim", "color", "versteckt"):
            self.assertNotIn(hidden, text)
        self.assertIn("| Artikel | Preis |", text)       # data table inside a layout table
        self.assertLess(text.index("Sehr geehrter"), text.index("| Artikel"))
        self.assertLess(text.index("| Artikel"), text.index("Ende"))
        self.assertEqual(result.table_heads[0], (("Artikel", "Preis"), ("Tee", "3,50")))
        self.assertEqual(len(result.table_heads), 2)     # the layout table is reported as well

    def test_short_invoice_is_a_document_and_spans_keep_columns(self):
        path = self.tmp / "rechnung.html"
        path.write_text("<html><body><p>Rechnung R-2026-114, Betrag 49,99 EUR, fällig am 15.12.2026</p>"
                        "<table><tr><th>Pos</th><th>Artikel</th><th>Preis</th></tr>"
                        "<tr><td rowspan=2>1</td><td>Tee</td><td>3,00</td></tr><tr><td>Kanne</td><td>9,00</td></tr>"
                        "<tr><td colspan=2>Summe</td><td>12,00</td></tr></table></body></html>", encoding="utf-8")
        result = HtmlReader().read(path)
        self.assertIn("| 1 | Tee | 3,00 |", result.text)
        self.assertIn("|  | Kanne | 9,00 |", result.text)
        self.assertIn("| Summe |  | 12,00 |", result.text)

    def test_nested_tables_are_all_reported(self):
        page = ("<html><body><table><tr><td><table><tr><th>Buchungstag</th><th>Betrag</th></tr>"
                "<tr><td>01.03.</td><td>5,00</td></tr></table></td></tr></table>"
                "<p>Kontoauszug zum Monatsende mit allen Buchungen des Kontos.</p></body></html>")
        path = self.tmp / "k.html"
        path.write_text(page, encoding="utf-8")
        self.assertIn(("Buchungstag", "Betrag"), [h[0] for h in HtmlReader().read(path).table_heads])

    def test_binary_with_a_text_name_is_refused(self):
        path = self.tmp / "bild.csv"
        path.write_bytes(b"JFIF\x00\x10" + bytes(range(256)) * 4)
        with self.assertRaises(UnreadableDocumentError):
            CsvReader().read(path)

    def test_decoration_is_not_paperwork(self):
        path = self.tmp / "logo.html"
        path.write_text("<html><body><img src='http://x/logo.png'><p>Hallo</p></body></html>", encoding="utf-8")
        with self.assertRaises(NotPaperworkError) as caught:
            HtmlReader().read(path)
        self.assertTrue(str(caught.exception).startswith("logo.html:"))


class XmlReaderTest(TempDirTestCase):
    def test_outline_and_payload(self):
        payload = "QUJD" * 600
        path = self.tmp / "r.xml"
        path.write_text(f'<?xml version="1.0"?><inv:Rechnung xmlns:inv="urn:erfunden" nummer="17">'
                        f'<Kopf><Datum>2027-01-05</Datum></Kopf><Anlage>{payload}</Anlage></inv:Rechnung>', encoding="utf-8")
        text = XmlReader().read(path).text
        self.assertEqual(text.splitlines(), [
            "XML-Dokument, Wurzel: Rechnung (urn:erfunden)", "Rechnung [nummer=17]", "  Kopf",
            "    Datum: 2027-01-05", "  Anlage: [eingebettete Daten, 2400 Zeichen]"])

    def test_entity_definitions_refused(self):
        path = self.tmp / "b.xml"
        path.write_text('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "yyyy">]><a>&x;</a>', encoding="utf-8")
        with self.assertRaises(UnreadableDocumentError):
            XmlReader().read(path)


class IcsReaderTest(TempDirTestCase):
    def test_invitation(self):
        path = self.tmp / "e.ics"
        path.write_text("BEGIN:VCALENDAR\r\nMETHOD:REQUEST\r\nBEGIN:VEVENT\r\nSUMMARY:Besprechung\\, Quartal\r\n"
                        "DTSTART;TZID=Europe/Berlin:20270105T093000\r\nDTEND:20270105T103000Z\r\n"
                        "ORGANIZER;CN=Erika Muster:mailto:erika@example.org\r\nATTENDEE;CN=Max:mailto:max@example.org\r\n"
                        "DESCRIPTION:Zeile eins\\nZeile\r\n  zwei\r\nBEGIN:VALARM\r\nSUMMARY:Alarm\r\nEND:VALARM\r\n"
                        "END:VEVENT\r\nEND:VCALENDAR\r\n", encoding="utf-8")
        text = IcsReader().read(path).text
        self.assertEqual(text.splitlines(), [
            "## Termin: Besprechung, Quartal", "Beginn: 2027-01-05 09:30 (Europe/Berlin)", "Ende: 2027-01-05 10:30 UTC",
            "Organisator: Erika Muster <erika@example.org>", "Teilnehmer: Max <max@example.org>", "Status: Einladung",
            "Beschreibung: Zeile eins", "Zeile zwei"])


class IcsAllDayTest(TempDirTestCase):
    def test_exclusive_end_of_a_whole_day_event(self):
        path = self.tmp / "t.ics"
        path.write_text("\n".join(["BEGIN:VCALENDAR", "BEGIN:VEVENT", "SUMMARY:Frist", "DTSTART;VALUE=DATE:20261215",
                                    "DTEND;VALUE=DATE:20261216", "END:VEVENT", "BEGIN:VEVENT", "SUMMARY:Urlaub",
                                    "DTSTART;VALUE=DATE:20261215", "DTEND;VALUE=DATE:20261218", "END:VEVENT",
                                    "END:VCALENDAR"]) + "\n")
        text = IcsReader().read(path).text
        self.assertEqual(text.splitlines(), ["## Termin: Frist", "Beginn: 2026-12-15", "", "## Termin: Urlaub",
                                             "Beginn: 2026-12-15", "Ende: 2026-12-17"])


class PkpassReaderTest(TempDirTestCase):
    def test_fields_with_translation(self):
        data = {"organizationName": "Erfundene Bahn", "description": "Fahrkarte", "serialNumber": "42",
                "barcodes": [{"message": "ABC123"}],
                "boardingPass": {"primaryFields": [{"key": "von", "label": "FROM", "value": "Musterstadt"}],
                                 "backFields": [{"key": "preis", "label": "PRICE", "value": 19.9, "currencyCode": "EUR"}]}}
        path = B.zip(self.tmp / "t.pkpass", {
            "pass.json": "﻿" + json.dumps(data),
            "de.lproj/pass.strings": '"FROM" = "Von";\n"PRICE" = "Preis";\n'.encode("utf-16")})
        text = PkpassReader().read(path).text
        self.assertEqual(text.splitlines(), [
            "Organisation: Erfundene Bahn", "Beschreibung: Fahrkarte", "Seriennummer: 42", "Barcode: ABC123",
            "Kartentyp: boardingPass", "Von: Musterstadt", "Preis: 19.9 EUR"])
