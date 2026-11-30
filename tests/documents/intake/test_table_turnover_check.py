"""TableTurnoverCheck: tables and structured text that look like account turnover are recognised,
ordinary paperwork tables (invoice, timesheet, list of invoices, utility bill) and an e-invoice with
its one payee IBAN pass. Invented data only."""
import unittest

from finanzanalyse.documents.intake.table_turnover_check import TableTurnoverCheck
from finanzanalyse.documents.localtext.extracted_text import ExtractedText

FAKE_IBAN = "DE00 1234 0000 0000 0000 00"


def tables(*heads) -> ExtractedText:
    return ExtractedText("erfundener Text\n", table_heads=tuple(tuple(tuple(r) for r in t) for t in heads))


def text(body: str) -> ExtractedText:
    return ExtractedText(body)


class HeadRowTest(unittest.TestCase):
    def assert_refused(self, *rows):
        self.assertIsNotNone(TableTurnoverCheck.reason(tables(rows)), rows)

    def assert_passes(self, *rows):
        self.assertIsNone(TableTurnoverCheck.reason(tables(rows)), rows)

    def test_turnover_heads_of_unknown_banks_are_refused(self):
        self.assert_refused(("Buchungsdatum", "Empfänger", "Betrag (EUR)"))
        self.assert_refused(("Wertstellung", "Verwendungszweck"))
        self.assert_refused(("Booking Date", "Payee", "Amount"))
        self.assert_refused(("Valuta", "Soll/Haben"))
        self.assert_refused(("Datum", "Gläubiger-ID", "Umsatz in EUR"))
        self.assert_refused(("Datum", "Empfaenger", "Betrag"))
        self.assert_refused(("Meine Rechnungen 2026",), ("Rechnung", "Buchungstag", "Verwendungszweck", "Summe"))

    def test_payment_account_exports_without_bank_words_are_refused(self):
        """review B3: PayPal, Revolut and a neobank list name no booking date and no account"""
        self.assert_refused(("Datum", "Uhrzeit", "Zeitzone", "Beschreibung", "Währung", "Brutto", "Entgelt", "Netto",
                             "Guthaben", "Transaktionscode", "Name"))
        self.assert_refused(("Type", "Product", "Started Date", "Completed Date", "Description", "Amount", "Fee",
                             "Currency", "State", "Balance"))
        self.assert_refused(("Datum", "Typ", "Wert", "Notiz"))
        self.assert_refused(("Date", "Text", "Balance"))

    def test_ordinary_paperwork_tables_pass(self):
        self.assert_passes(("Pos", "Bezeichnung", "Menge", "Einzelpreis", "Betrag"))
        self.assert_passes(("Datum", "Leistung", "Stunden", "Betrag"))
        self.assert_passes(("Leistungsdatum", "Beschreibung", "Menge", "Preis", "Betrag (EUR)"))
        self.assert_passes(("Datum", "Rechnungsnr", "Betrag"))
        self.assert_passes(("Kostenart", "Gesamtkosten", "Verteilerschlüssel", "Ihr Anteil"))
        self.assert_passes(("Rechnungsbetrag", "Fälligkeitsdatum", "Kontaktperson"))


class RowsTest(unittest.TestCase):
    def test_three_rows_with_iban_date_and_amount_are_refused(self):
        rows = [("Spalte A", "Spalte B", "Spalte C", "Spalte D")]
        rows += [(f"0{i}.03.2026", "Erfundene Firma", FAKE_IBAN, f"-1{i},50") for i in range(1, 4)]
        self.assertIn("IBAN, Datum und Betrag", TableTurnoverCheck.reason(tables(rows)))
        self.assertIsNone(TableTurnoverCheck.reason(tables(rows[:3])), "two such rows are not enough")

    def test_spreadsheet_values_count_too(self):
        rows = [(f"2026-03-0{i}", FAKE_IBAN.replace(" ", ""), "-12.5") for i in range(1, 4)]
        self.assertIsNotNone(TableTurnoverCheck.reason(tables(rows)))


class TextTest(unittest.TestCase):
    def test_account_formats_are_refused(self):
        camt = ('<?xml version="1.0"?><Document xmlns="urn:iso:std:iso:20022:tech:xsd:camt.053.001.02">'
                "<BkToCstmrStmt><Stmt><Acct><Id><IBAN>DE00123400000000000000</IBAN></Id></Acct></Stmt>"
                "</BkToCstmrStmt></Document>\n")
        mt940 = ":20:STARTUMSE\n:25:12340000/4711\n:28C:00001/001\n:60F:C260301EUR100,00\n:61:2603010301D12,50N\n"
        for body in (camt, mt940, "<OFX>\n<STMTTRN>\n", "!Type:Bank\nD03/01/2026\nT-12.50\n"):
            self.assertIsNotNone(TableTurnoverCheck.reason(text(body)), body)

    def test_e_invoice_letter_and_calendar_pass(self):
        ubl = ('<?xml version="1.0"?><Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2">'
               "<cbc:ID>RE-2026-001</cbc:ID><cac:PaymentMeans><cac:PayeeFinancialAccount>"
               f"<cbc:ID>{FAKE_IBAN.replace(' ', '')}</cbc:ID></cac:PayeeFinancialAccount></cac:PaymentMeans>"
               "<cbc:PayableAmount>119.00</cbc:PayableAmount></Invoice>\n")
        letter = (f"Rechnung Nr. 7 vom 01.03.2026\nBetrag: 119,00 EUR\nBitte überweisen auf IBAN {FAKE_IBAN}.\n"
                  "Zahlbar bis 15.03.2026.\n")
        calendar = "BEGIN:VCALENDAR\nBEGIN:VEVENT\nDTSTART:20260301T100000\nSUMMARY:Zahnarzt\nEND:VEVENT\n"
        for body in (ubl, letter, calendar):
            self.assertIsNone(TableTurnoverCheck.reason(text(body)), body)

    def test_names(self):
        self.assertIsNotNone(TableTurnoverCheck.reason(text("x\n"), ("20260301-12340000-umsatz.CSV",)))
        self.assertIsNone(TableTurnoverCheck.reason(text("x\n"), ("Umsatzsteuer-Voranmeldung 2026.xlsx",)))


if __name__ == "__main__":
    unittest.main()
