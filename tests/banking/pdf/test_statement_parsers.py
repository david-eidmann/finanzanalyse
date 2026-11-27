"""The three statement layouts, the layout detection and the hard balance check - on invented
statements written as PDF in the real positions."""
import datetime

from banking.pdf.invented_statement import GIRO, LOAN, InventedStatement
from banking.pdf.statement_pdf_writer import StatementPdfWriter
from finanzanalyse.banking.bank_file_error import BankFileError
from finanzanalyse.banking.pdf.layout_detector import LayoutDetector
from finanzanalyse.banking.pdf.not_a_statement_error import NotAStatementError
from finanzanalyse.banking.pdf.pdf_text_extractor import PdfTextExtractor
from finanzanalyse.banking.pdf.sparkasse_pdf_importer import SparkassePdfImporter
from finanzanalyse.banking.pdf.statement_check import StatementCheck
from finanzanalyse.banking.pdf.statement_error import StatementError
from support.scratch_dirs import TempDirTestCase

D = datetime.date


class StatementCase(TempDirTestCase):
    def statement(self, invented: InventedStatement, name: str = "auszug.pdf"):
        document = PdfTextExtractor().read(invented.write(self.tmp / name))
        return LayoutDetector().parser_for(document).parse(document)


class LayoutATest(StatementCase):
    def invented(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "1.000,00+", 7)
        s.booking_a("03.08.2020", "30.07.2020", "Entgeltinformation", "0,00+", "siehe Anlage Nr. 1")
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "12,50-", "Laden Muster//Musterstadt/DE",
                    "2020-08-01T10:00 Debitk.0 2021-12")
        s.booking_a("04.08.2020", "04.08.2020", "Basislastschrift", "1.234,56-", "Firma Beispiel Rechnung 12,50",
                    "Gläubiger-ID: DE98ZZZ09999999999")
        s.booking_a("05.08.2020", "05.08.2020", "GutschriftÜberweisung", "300,00+", "Erika Muster Geschenk")
        return s

    def test_balances_bookings_and_columns(self):
        s = self.invented().closing("31.08.2020", "52,94+")
        s.margin_mark_on_row = 3          # a fold mark in the margin is no text
        st = self.statement(s)
        self.assertEqual((st.layout, st.kind, st.account_number, st.iban, st.year, st.number),
                         ("A", "giro", "4711", GIRO, 2020, 8))
        self.assertEqual((st.opening.balance_date, st.opening.cents, st.closing.balance_date, st.closing.cents),
                         (D(2020, 7, 31), 100000, D(2020, 8, 31), 5294))
        self.assertEqual((st.period_start, st.period_end), (D(2020, 8, 1), D(2020, 8, 31)))
        self.assertEqual([b.amount_cents for b in st.bookings], [0, -1250, -123456, 30000])
        fee, card, debit, credit = st.bookings
        self.assertEqual((fee.booking_date, fee.value_date, fee.booking_text), (D(2020, 8, 3), D(2020, 7, 30),
                                                                                "Entgeltinformation"))
        self.assertEqual(card.purpose_lines, ("Laden Muster//Musterstadt/DE", "2020-08-01T10:00 Debitk.0 2021-12"))
        self.assertEqual(card.counterparty_name, "Laden Muster")
        self.assertEqual(debit.purpose, "Firma Beispiel Rechnung 12,50 Gläubiger-ID: DE98ZZZ09999999999",
                         "a number at the end of a purpose line is text, not the amount")
        self.assertEqual((debit.creditor_id, debit.counterparty_name), ("DE98ZZZ09999999999", None))
        self.assertEqual(credit.booking_text, "GutschriftÜberweisung")
        self.assertEqual([b.number for b in st.bookings], [1, 2, 3, 4])

    def test_block_continues_on_the_next_page(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "100,00+", 7)
        for _ in range(32):                  # the page holds 34 rows: opening, 32 bookings, one more
            s.booking_a("03.08.2020", "03.08.2020", "Basislastschrift", "1,00-")
        s.booking_a("04.08.2020", "04.08.2020", "Überweisung online", "2,00-", "Zeile eins", "Zeile zwei", "Zeile drei")
        s.closing("31.08.2020", "66,00+")
        st = self.statement(s)
        last = st.bookings[-1]
        self.assertEqual(len(s.pages()), 2)
        self.assertEqual(last.purpose_lines, ("Zeile eins", "Zeile zwei", "Zeile drei"))
        self.assertEqual((last.page, len(st.bookings)), (1, 33))

    def test_statement_that_does_not_add_up_is_refused(self):
        st = self.statement(self.invented().closing("31.08.2020", "52,95+"))
        with self.assertRaises(StatementError) as cm:
            StatementCheck().verify(st, "auszug.pdf")
        self.assertIn("Differenz -0,01 €", str(cm.exception))
        self.assertIn("Auszug 8/2020", str(cm.exception))

    def test_opening_balance_of_the_wrong_statement_is_refused(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "1,00+", 6).closing("31.08.2020", "1,00+")
        with self.assertRaisesRegex(StatementError, "Auszug Nr. 6, erwartet 7"):
            self.statement(s)

    def test_two_amounts_in_one_block_are_refused(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "10,00+", 7)
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "1,00-")
        s.rows.append(([(165.5, "Laden")], "2,00-"))
        s.closing("31.08.2020", "7,00+")
        with self.assertRaisesRegex(StatementError, "2 Beträge statt genau einem"):
            self.statement(s)

    def test_amount_in_the_format_of_the_other_layout_is_refused(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "10,00+", 7)
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "-1,00").closing("31.08.2020", "9,00+")
        with self.assertRaisesRegex(StatementError, "kein Betrag dieses Layouts"):
            self.statement(s)

    def test_missing_closing_balance_is_refused(self):
        s = InventedStatement.giro_a(8, 2020).opening("31.07.2020", "10,00+", 7)
        s.booking_a("03.08.2020", "03.08.2020", "Kartenzahlung", "1,00-")
        with self.assertRaisesRegex(StatementError, "Endsaldo .* fehlt"):
            self.statement(s)


class LayoutBTest(StatementCase):
    def test_leading_sign_value_date_only_when_it_differs(self):
        s = InventedStatement.giro_b(6, 2025, duplicate=True).opening("30.05.2025", "2.000,00", 5)
        s.booking_b("02.06.2025", "Entgeltinformation", "0,00", "siehe Anlage Nr. 1", value="30.05.2025")
        s.booking_b("02.06.2025", "Basislastschrift", "-43,81", "BEISPIEL VERSAND S.A. 123-456 Mus terstadt")
        s.booking_b("03.06.2025", "GutschriftÜberweisung", "10,00", "Erika Muster Abo")
        s.booking_b("04.06.2025", "Überweisung online", "-1.000,00", "Max Mustermann DATUM",
                    "03.06.2025, 12.14 UHR")        # a purpose line starting with a date is no booking
        st = self.statement(s.closing("30.06.2025", "966,19", time="20:03"))
        self.assertEqual((st.layout, st.year, st.number), ("B", 2025, 6))
        self.assertEqual([b.amount_cents for b in st.bookings], [0, -4381, 1000, -100000])
        fee, debit, credit, transfer = st.bookings
        self.assertEqual((fee.booking_text, fee.value_date), ("Entgeltinformation", D(2025, 5, 30)))
        self.assertEqual(debit.value_date, D(2025, 6, 2), "no value date printed: it is the booking day")
        self.assertEqual(debit.purpose, "BEISPIEL VERSAND S.A. 123-456 Mus terstadt", "printed text is kept")
        self.assertEqual(transfer.purpose_lines, ("Max Mustermann DATUM", "03.06.2025, 12.14 UHR"))
        StatementCheck().verify(st, "auszug.pdf")

    def test_layout_is_detected_from_the_content_not_the_name(self):
        s = InventedStatement.giro_b(1, 2024).opening("29.12.2023", "5,00", 13).closing("31.01.2024", "5,00")
        st = self.statement(s, name="Konto_0000000001-Jahresauszug_2020.pdf")
        self.assertEqual((st.layout, st.number, st.bookings), ("B", 1, ()))


class LoanLayoutTest(StatementCase):
    def test_annual_statement(self):
        s = InventedStatement.loan("01.01.2024", "31.12.2024").text_row("Kontostand am 01.01.2024", "0,00")
        s.booking_b("02.01.2024", "Darlehensauszahlung", "-25.000,00")
        s.booking_b("29.02.2024", "Darlehenszins", "-20,00", value="30.02.2024")
        s.booking_b("29.02.2024", "Darlehensleistung", "20,00", value="30.02.2024")
        st = self.statement(s.text_row("Kontostand am 31.12.2024", "-25.000,00"))
        self.assertEqual((st.layout, st.kind, st.account_number, st.iban, st.year, st.number),
                         ("C", "loan", "990011", LOAN, 2024, None))
        self.assertEqual((st.opening.balance_date, st.closing.balance_date), (D(2023, 12, 31), D(2024, 12, 31)),
                         "the balance 'am 01.01.' is the one before the period: end of 31.12.")
        self.assertEqual((st.period_start, st.period_end), (D(2024, 1, 1), D(2024, 12, 31)))
        interest = st.bookings[1]
        self.assertEqual((interest.value_date, interest.value_date_raw), (None, "30.02.2024"))
        StatementCheck().verify(st, "j.pdf")

    def test_annual_statement_without_bookings_prints_only_the_closing_balance(self):
        s = InventedStatement.loan("02.11.2023", "31.12.2023").text_row("Kontostand am 31.12.2023", "0,00")
        st = self.statement(s)
        self.assertEqual((st.opening.balance_date, st.opening.cents, st.closing.cents), (D(2023, 11, 1), 0, 0))

    def test_parsed_file_has_no_statement_number(self):
        s = InventedStatement.loan("01.01.2024", "31.12.2024").text_row("Kontostand am 01.01.2024", "-5,00")
        path = s.text_row("Kontostand am 31.12.2024", "-5,00").write(self.tmp / "j.pdf")
        parsed = SparkassePdfImporter().parse(path)
        self.assertEqual((parsed.statement_year, parsed.statement_no, parsed.identity.kind), (None, None, "loan"))
        self.assertEqual(parsed.file_stem(), "2024-01-01_2024-12-31_sparkasse_pdf_statement")


class DetectionTest(StatementCase):
    def test_bank_letter_is_no_statement(self):
        path = StatementPdfWriter().write(self.tmp / "Konto_0000004711-Auszug_2020_0001.pdf", [[
            (68.0, 100.0, "Information zur Einlagensicherung"),
            (68.0, 120.0, "Ihr Kontoauszug zeigt den Kontostand am Monatsende."),
            (70.9, 140.0, "Datum Erläuterung Betrag EUR")]])
        with self.assertRaisesRegex(NotAStatementError, "kein Kontoauszug .* übersprungen"):
            SparkassePdfImporter().parse(path)

    def test_pdf_without_text_is_no_statement(self):
        path = StatementPdfWriter().write(self.tmp / "scan.pdf", [[]])
        with self.assertRaisesRegex(NotAStatementError, "keinen Text"):
            SparkassePdfImporter().parse(path)

    def test_statement_title_with_unknown_columns_is_refused(self):
        path = StatementPdfWriter().write(self.tmp / "neu.pdf", [[
            (68.0, 286.0, "Kontoauszug 1/2027 Seite 1 von 1"), (70.9, 320.0, "Tag Text Betrag")]])
        with self.assertRaisesRegex(StatementError, "unbekanntem Layout"):
            SparkassePdfImporter().parse(path)

    def test_broken_pdf_is_refused(self):
        path = self.tmp / "kaputt.pdf"
        path.write_bytes(b"%PDF-1.4\nnothing else")
        with self.assertRaisesRegex(BankFileError, "lässt sich nicht lesen"):
            SparkassePdfImporter().parse(path)

    def test_sniff(self):
        self.assertTrue(SparkassePdfImporter.sniff(b"%PDF-1.7\n..."))
        self.assertFalse(SparkassePdfImporter.sniff(b'"Auftragskonto";"Buchungstag"'))
