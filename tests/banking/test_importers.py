import datetime

from banking.bank_files import (CAMT_HEADER, GIRO, LEGACY_HEADER, LOAN, SHORT_HEADER, camt_row, consors_row,
                                quoted, short_row, write_consors, write_sparkasse)
from finanzanalyse.banking.bank_file_error import BankFileError
from finanzanalyse.banking.iban import Iban
from finanzanalyse.banking.importer_catalog import ImporterCatalog
from support.scratch_dirs import TempDirTestCase


class SparkasseImporterTest(TempDirTestCase):
    def parse(self, path):
        return ImporterCatalog().detect(path).parse(path)

    def test_camt_with_category_pending_and_odd_values(self):
        rows = [camt_row("24.11.26", "-140,76", text="FOLGELASTSCHRIFT", value="01.12.26", info="Umsatz vorgemerkt", category=""),
                camt_row("20.11.26", "-12,50", category="Lebensmittel"),
                camt_row("30.11.26", "-3,00", value="30.02.26", iban="", category=""),
                camt_row("01.11.26", "1.234,56", text="GUTSCHR. UEBERWEISUNG", iban="12345", category="")]
        parsed = self.parse(write_sparkasse(self.tmp / "a.CSV", CAMT_HEADER, rows, kategorie=True))
        self.assertEqual(parsed.format, "sparkasse_camt_csv")
        self.assertEqual((parsed.identity.bank, parsed.identity.account_number, parsed.identity.kind, parsed.identity.iban),
                         ("Sparkasse", "4711", "giro", GIRO))
        self.assertEqual(parsed.pending_count, 1)
        self.assertEqual([b.line for b in parsed.bookings], [3, 4, 5])
        first, odd, credit = parsed.bookings
        self.assertEqual((first.amount_cents, first.purpose, first.bank_category), (-1250, "Einkauf Laden", "Lebensmittel"))
        self.assertEqual((odd.value_date, odd.value_date_raw, odd.counterparty_iban), (None, "30.02.26", None))
        self.assertEqual((credit.amount_cents, credit.counterparty_iban), (123456, "12345"), "not an IBAN: kept as delivered")
        self.assertEqual((parsed.period_start, parsed.period_end), (datetime.date(2026, 11, 1), datetime.date(2026, 11, 30)))
        self.assertTrue(first.raw.startswith(f'"{GIRO}";"20.11.26"'))

    def test_camt_17_columns_and_unknown_info(self):
        parsed = self.parse(write_sparkasse(self.tmp / "b.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00")]))
        self.assertIsNone(parsed.bookings[0].bank_category)
        bad = write_sparkasse(self.tmp / "c.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00", info="Umsatz storniert")])
        with self.assertRaisesRegex(BankFileError, "Zeile 2: unbekannter Status"):
            self.parse(bad)

    def test_a_file_holds_exactly_one_account_and_readable_rows(self):
        two = write_sparkasse(self.tmp / "d.CSV", CAMT_HEADER, [camt_row("02.01.25", "-1,00"),
                                                                camt_row("02.01.25", "-2,00", account=LOAN)])
        with self.assertRaisesRegex(BankFileError, "Zeile 3: anderes Auftragskonto"):
            self.parse(two)
        bad_amount = write_sparkasse(self.tmp / "e.CSV", CAMT_HEADER, [camt_row("02.01.25", "12.34")])
        with self.assertRaisesRegex(BankFileError, "e.CSV, Zeile 2"):
            self.parse(bad_amount)
        bad_date = write_sparkasse(self.tmp / "f.CSV", CAMT_HEADER, [camt_row("31.02.25", "-1,00")])
        with self.assertRaisesRegex(BankFileError, "Buchungstag"):
            self.parse(bad_date)

    def test_loan_account_figures_and_balance(self):
        purpose = "ReNr. 1 Darl.-Leistung 990011 Für 01.10.2026 - 30.10.2026 "
        rows = [camt_row("30.10.26", "1000,00", text="GUTSCHRIFT", purpose=purpose + "Saldo: 9.000,00- ", account=LOAN, iban=GIRO),
                camt_row("30.10.26", "-20,00", text="DARLEHENSZINSEN", purpose="Darlehenszins ", account=LOAN, iban="0000926903"),
                camt_row("30.09.26", "1000,00", text="GUTSCHRIFT", purpose=purpose + "Tilgung 980,00 ", account=LOAN, iban=GIRO),
                camt_row("30.09.26", "-20,00", text="DARLEHENSZINSEN", purpose="Darlehenszins ", account=LOAN, iban="0000926903"),
                camt_row("29.08.26", "20,00", text="GUTSCHRIFT", purpose=purpose + "Zinsen 20,00 ", account=LOAN, iban=GIRO)]
        parsed = self.parse(write_sparkasse(self.tmp / "loan.CSV", CAMT_HEADER, rows))
        self.assertEqual(parsed.identity.kind, "loan")
        self.assertEqual([(b.balance_date.isoformat(), b.balance_cents) for b in parsed.balances], [("2026-10-30", -900000)])
        self.assertEqual({line: (d.principal_cents, d.interest_cents) for line, d in parsed.loan_details.items()},
                         {4: (98000, None), 6: (None, 2000)})
        self.assertEqual(parsed.loan_details[4].period_start, datetime.date(2026, 10, 1))

    def test_giro_paying_a_loan_installment_stays_giro(self):
        row = camt_row("30.10.26", "-1000,00", text="EINZUG RATE/ANNUITAET",
                       purpose="Darl.-Leistung 990011 Für 01.10.2026 - 30.10.2026 Saldo: 9.000,00-", iban=LOAN)
        parsed = self.parse(write_sparkasse(self.tmp / "g.CSV", CAMT_HEADER, [row]))
        self.assertEqual((parsed.identity.kind, parsed.balances, parsed.loan_details), ("giro", [], {}))

    def test_short_export_with_only_debits_is_flagged(self):
        rows = [short_row(f"{d:02d}.03.24", "-1,00") for d in range(1, 21)]
        parsed = self.parse(write_sparkasse(self.tmp / "s.CSV", SHORT_HEADER, rows))
        self.assertEqual((parsed.format, parsed.content_filter, len(parsed.bookings)), ("sparkasse_short_csv", "debits_only", 20))
        self.assertIn("nur Belastungen", parsed.warnings[0])
        rows[0] = short_row("01.03.24", "5,00")
        self.assertEqual(self.parse(write_sparkasse(self.tmp / "t.CSV", SHORT_HEADER, rows)).content_filter, "none")


class OtherFormatsTest(TempDirTestCase):
    def test_consorsbank_umsatzuebersicht(self):
        rows = [consors_row("24.11.2026", "-1.974,58", value="26.11.2026"),
                consors_row("09.11.2026", "1.000,00", text="EURO-Überweisung", purpose="Übertrag", name="Erika Muster",
                            iban=GIRO, bic="TESTDEFFXXX")]
        path = write_consors(self.tmp / "Umsatzübersicht_123456789.csv", rows)
        parsed = ImporterCatalog().detect(path).parse(path)
        self.assertEqual(parsed.format, "consorsbank_umsatz_csv")
        identity = parsed.identity
        self.assertEqual((identity.bank, identity.account_number, identity.kind, identity.owner),
                         ("Consorsbank", "123456789", "clearing", "Erika Muster"))
        self.assertEqual(identity.iban, Iban.from_german("76030080", "123456789"))
        self.assertTrue(Iban.is_valid(identity.iban))
        self.assertEqual(parsed.exported_at, "2026-11-27T01:02:20")
        self.assertEqual([(b.balance_date.isoformat(), b.balance_cents) for b in parsed.balances], [("2026-11-27", 123456)])
        purchase, transfer = parsed.bookings
        self.assertEqual((purchase.line, purchase.amount_cents, purchase.counterparty_name, purchase.value_date),
                         (10, -197458, None, datetime.date(2026, 11, 26)))
        self.assertEqual((transfer.counterparty_iban, transfer.bank_category), (GIRO, "Wertpapierkauf"))

    def test_consors_without_bookings_and_broken_preamble(self):
        empty = write_consors(self.tmp / "u.csv", [])
        self.assertEqual(ImporterCatalog().detect(empty).parse(empty).bookings, [])
        broken = self.tmp / "v.csv"
        broken.write_bytes(empty.read_bytes().replace("Saldo;Währung".encode(), "Stand;Währung".encode()))
        with self.assertRaisesRegex(BankFileError, "Kopf von 'Kontostand'"):
            ImporterCatalog().detect(broken).parse(broken)

    def test_legacy_and_unknown_formats_are_refused(self):
        legacy = self.tmp / "alt.CSV"
        legacy.write_bytes((quoted(LEGACY_HEADER.split(";")) + "\n").encode("cp1252"))
        with self.assertRaisesRegex(BankFileError, "altes Sparkasse-Format mit 11 Spalten.*CSV-CAMT"):
            ImporterCatalog().detect(legacy)
        for name, content in (("x.csv", b"Datum;Betrag\n01.01.2026;5,00\n"), ("y.pdf", b"%PDF-1.4\x00\xff"), ("z.csv", b"")):
            with self.subTest(name=name):
                (self.tmp / name).write_bytes(content)
                with self.assertRaisesRegex(BankFileError, "unbekanntes Dateiformat"):
                    ImporterCatalog().detect(self.tmp / name)

    def test_iban_helpers(self):
        self.assertTrue(Iban.is_valid("DE89370400440532013000"))   # the textbook example IBAN
        self.assertFalse(Iban.is_valid("DE89370400440532013001"))
        self.assertEqual(Iban.from_german("37040044", "532013000"), "DE89370400440532013000")
        self.assertEqual(Iban.german_account_number("DE89370400440532013000"), "532013000")
        self.assertEqual(Iban.normalize(" de89 3704 0044 0532 0130 00 "), "DE89370400440532013000")
