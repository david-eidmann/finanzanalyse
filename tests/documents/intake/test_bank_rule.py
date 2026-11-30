"""BankRule: bank exports and turnover never reach the API in the new file types (csv, spreadsheets,
documents, xml) - recognised in the file's bytes, in a table saved from an export, by turnover columns,
rows or account formats, and by the zip they came in; a file whose text was not read is refused (fail
closed). Ordinary paperwork passes, and PDFs are judged by the guard exactly as before. Invented data."""
from banking.bank_files import (CAMT_HEADER, LEGACY_HEADER, SHORT_HEADER, camt_row, consors_row, short_row,
                                write_consors, write_sparkasse)
from banking.pdf.statement_pdf_writer import StatementPdfWriter
from documents.intake.test_bank_statement_guard import statement
from finanzanalyse.documents.intake.bank_rule import BankRule
from finanzanalyse.documents.intake.bank_statement_error import BankStatementError
from finanzanalyse.documents.intake.bank_statement_guard import BankStatementGuard
from finanzanalyse.documents.intake.source_rules import SourceRules
from finanzanalyse.documents.localtext.extracted_text import ExtractedText
from support.scratch_dirs import TempDirTestCase

FAKE_IBAN = "DE00 1234 0000 0000 0000 00"
NOT_SNIFFABLE = b"PK\x03\x04 erfundene komprimierte Bytes"     # an xlsx: nothing readable in its bytes


def extracted(*heads, body="erfundener Text\n") -> ExtractedText:
    return ExtractedText(body, table_heads=tuple(tuple(tuple(r) for r in t) for t in heads))


def as_spreadsheet(path):
    """the rows of a csv export as a spreadsheet reader hands them on: quotes gone, cells stripped"""
    lines = path.read_bytes().decode("utf-8-sig" if path.name.startswith("consors") else "cp1252").splitlines()
    return [tuple(c.strip('"').strip() for c in line.split(";")) for line in lines]


class BankRuleCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.rule = BankRule(BankStatementGuard(SourceRules()))

    def put(self, name, data) -> object:
        path = self.tmp / name
        path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
        return path

    def refused(self, path, ex=None, **kw) -> str:
        with self.assertRaises(BankStatementError) as caught:
            self.rule.check(path, ex.text if ex else None, extracted=ex, **kw)
        message = str(caught.exception)
        self.assertIn("geht nie an die API; nur mit --lokal ablegen", message)
        return message

    def passes(self, path, ex=None, **kw):
        self.rule.check(path, ex.text if ex else None, extracted=ex, **kw)

    def exports(self):
        return [write_sparkasse(self.tmp / "camt.csv", CAMT_HEADER, [camt_row("01.08.2026", "-1,00")]),
                write_sparkasse(self.tmp / "kurz.csv", SHORT_HEADER, [short_row("01.08.2026", "-1,00")]),
                write_sparkasse(self.tmp / "alt.csv", LEGACY_HEADER, []),
                write_consors(self.tmp / "consors.csv", [consors_row("02.08.2026", "-50,00")])]


class ExportTest(BankRuleCase):
    def test_csv_exports_of_every_known_format_are_refused_by_their_bytes(self):
        for path in self.exports():
            self.assertIn(f"{path.name}: ist ein Bankexport", self.refused(path, extracted(body="x\n")))

    def test_the_same_exports_saved_as_spreadsheet_are_refused_by_their_table(self):
        for path in self.exports():
            rows = as_spreadsheet(path)
            sheet = self.put(path.stem + ".xlsx", NOT_SNIFFABLE)
            self.assertIn("enthält einen Bankexport als Tabelle", self.refused(sheet, extracted(rows)), path.name)
            below_a_title = [("Erfundene Übersicht", "", ""), ("", "", "")] + rows
            self.assertIn("als Tabelle", self.refused(sheet, extracted(below_a_title)), path.name)

    def test_turnover_columns_of_an_unknown_bank_are_refused(self):
        sheet = self.put("liste.ods", NOT_SNIFFABLE)
        heads = [("Buchungsdatum", "Empfänger", "Betrag (EUR)"), ("2026-03-01", "Erfundene GmbH", "-12.5")]
        self.assertIn("sieht nach Kontoumsätzen aus (Tabellenkopf", self.refused(sheet, extracted(heads)))

    def test_rows_with_iban_date_and_amount_are_refused(self):
        sheet = self.put("liste.xlsx", NOT_SNIFFABLE)
        rows = [(f"0{i}.03.2026", "Erfundene Firma", FAKE_IBAN, f"-1{i},50") for i in range(1, 4)]
        self.assertIn("IBAN, Datum und Betrag", self.refused(sheet, extracted(rows)))

    def test_a_camt_file_is_refused_even_when_the_reader_drops_the_tags(self):
        xml = self.put("export.xml", '<?xml version="1.0"?>\n<Document xmlns="urn:iso:std:iso:20022:tech:xsd:'
                                     'camt.053.001.02"><BkToCstmrStmt><Amt>12.50</Amt></BkToCstmrStmt></Document>\n')
        self.assertIn("Kontodaten-Format", self.refused(xml, extracted(body="12.50\n")))


class FailClosedTest(BankRuleCase):
    def test_a_member_of_a_zip_named_like_statements_is_refused(self):
        member = self.put("brief.docx", NOT_SNIFFABLE)
        message = self.refused(member, extracted(body="Erfundener Brief.\n"), container_name="Kontoauszuege.zip")
        self.assertIn("stammt aus dem Archiv 'Kontoauszuege.zip'", message)
        self.passes(member, extracted(body="Erfundener Brief.\n"), container_name="Briefe 2026.zip")

    def test_a_local_text_file_without_extracted_text_is_refused(self):
        self.assertIn("nicht lokal gelesen", self.refused(self.put("tabelle.xlsx", NOT_SNIFFABLE)))


class TextFileTest(BankRuleCase):
    """review B1: a .txt goes to the API as a whole - account formats and exports saved as .txt are refused"""
    def txt(self, name, data):
        path = self.put(name, data)
        local_text = path.read_bytes().decode("cp1252", errors="replace")     # as the plain text reader may give it
        try:
            self.rule.check(path, local_text)
        except BankStatementError as e:
            return str(e)
        return None

    def test_account_files_saved_as_txt_are_refused(self):
        mt940 = ":20:STARTUMSE\r\n:25:12340000/4711\r\n:28C:00001/001\r\n:60F:C260301EUR100,00\r\n" \
                ":61:2603010301DR12,50NMSCNONREF\r\n:86:KARTENZAHLUNG\r\n:62F:C260301EUR87,50\r\n-\r\n"
        ofx = "OFXHEADER:100\n<OFX><STMTTRN><TRNAMT>-12.50</TRNAMT></STMTTRN></OFX>\n"
        dkb = ('"Buchungsdatum";"Wertstellung";"Status";"Zahlungspflichtige*r";"Zahlungsempfänger*in";'
               '"Verwendungszweck";"Umsatztyp";"IBAN";"Betrag (€)"\n'
               f'"01.03.26";"01.03.26";"Gebucht";"Erika Muster";"Erfundener Laden";"Einkauf";"Ausgang";'
               f'"{FAKE_IBAN}";"-12,50"\n')
        unicode_text = "\r\n".join("\t".join(c.strip('"') for c in line.split(";"))
                                   for line in (self.exports()[0].read_bytes().decode("cp1252").splitlines()))
        for name, data in (("export.txt", mt940), ("konto.txt", ofx), ("dkb.txt", dkb),
                           ("tabelle.txt", (unicode_text + "\r\n").encode("utf-16"))):
            self.assertIsNotNone(self.txt(name, data), name)

    def test_an_ordinary_letter_as_txt_passes(self):
        letter = (f"Sehr geehrte Damen und Herren,\n\nanbei die Rechnung Nr. 7 vom 01.03.2026, Betrag 119,00 EUR.\n"
                  f"Bitte überweisen Sie auf IBAN {FAKE_IBAN}, Verwendungszweck RE-7.\n\nMit freundlichen Grüßen\n")
        self.assertIsNone(self.txt("brief.txt", letter))
        self.assertIsNone(self.txt("leer.txt", ""))


class PassesTest(BankRuleCase):
    def test_ordinary_paperwork_passes(self):
        invoice = [("Pos", "Bezeichnung", "Menge", "Einzelpreis", "Betrag"), ("1", "Erfundene Ware", "2", "5", "10")]
        self.passes(self.put("rechnung.xlsx", NOT_SNIFFABLE), extracted(invoice))
        e_invoice = (f"<Invoice><cac:PayeeFinancialAccount><cbc:ID>{FAKE_IBAN.replace(' ', '')}</cbc:ID>"
                     "</cac:PayeeFinancialAccount><cbc:PayableAmount>119.00</cbc:PayableAmount></Invoice>\n")
        self.passes(self.put("rechnung.xml", e_invoice), extracted(body=e_invoice))
        calendar = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20260301T100000\nSUMMARY:Zahnarzt\nEND:VEVENT\n"
        self.passes(self.put("termin.ics", calendar), extracted(body=calendar))
        self.passes(self.put("notizen.docx", NOT_SNIFFABLE), extracted(body="Erfundene Notiz.\n"))


class PdfUnchangedTest(BankRuleCase):
    def test_pdfs_are_judged_by_the_guard_as_before(self):
        self.assertIn("ist ein Kontoauszug (vom Bankimport erkannt)", self.refused(statement(self.tmp / "a.pdf")))
        normal = StatementPdfWriter().write(self.tmp / "rechnung.pdf", [[(50, 50, "Erfundene Rechnung Nr. 1")]])
        self.rule.check(normal, "Erfundene Rechnung Nr. 1\n")
