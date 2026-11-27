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
        rows[0] = short_row("01.03.24", "0,00")
        self.assertEqual(self.parse(write_sparkasse(self.tmp / "u.CSV", SHORT_HEADER, rows)).content_filter, "none",
                         "a 0,00 row shows that the export was not filtered to debits")

    def test_export_with_only_credits_is_flagged(self):
        rows = [camt_row(f"{d:02d}.03.24", "1,00") for d in range(1, 21)]
        parsed = self.parse(write_sparkasse(self.tmp / "h.CSV", CAMT_HEADER, rows))
        self.assertEqual(parsed.content_filter, "credits_only")
        self.assertIn("nur Gutschriften", parsed.warnings[0])
        self.assertEqual(self.parse(write_sparkasse(self.tmp / "i.CSV", CAMT_HEADER, rows[:19])).content_filter, "none",
                         "a short file proves nothing")

    def test_utf8_export_is_not_read_as_cp1252(self):
        """read as cp1252, a UTF-8 file would store 'MÃ¼ller' without any error"""
        cp1252 = write_sparkasse(self.tmp / "cp.CSV", CAMT_HEADER,
                                 [camt_row("02.01.25", "-1,00", purpose="Bäckerei Müller Straße", name="Jörg Weiß")])
        text = cp1252.read_bytes().decode("cp1252")
        for name, data in (("utf8.CSV", text.encode("utf-8")), ("utf8bom.CSV", text.encode("utf-8-sig"))):
            with self.subTest(name=name):
                (self.tmp / name).write_bytes(data)
                booking = self.parse(self.tmp / name).bookings[0]
                self.assertEqual((booking.purpose, booking.counterparty_name), ("Bäckerei Müller Straße", "Jörg Weiß"))
        self.assertEqual(self.parse(cp1252).bookings[0].purpose, "Bäckerei Müller Straße")

    def test_a_cut_off_download_is_refused(self):
        """every field is quoted and 'Info' is the last obligatory one: a file cut inside a row
        cannot pass (cut exactly between two rows it is a shorter, still true export)"""
        whole = write_sparkasse(self.tmp / "ganz.CSV", CAMT_HEADER,
                                [camt_row("03.01.25", "-2,00"), camt_row("02.01.25", "-1.234,56")]).read_bytes()
        last_row = len(whole) - whole.rstrip(b"\n").rfind(b"\n") - 1
        for cut in range(2, last_row):
            (self.tmp / "teil.CSV").write_bytes(whole[:-cut])
            with self.subTest(cut=cut), self.assertRaises(BankFileError):
                self.parse(self.tmp / "teil.CSV")
        (self.tmp / "teil.CSV").write_bytes(whole[:-last_row])
        self.assertEqual(len(self.parse(self.tmp / "teil.CSV").bookings), 1)

    def test_two_digit_years_and_the_kind_of_evidence(self):
        parsed = self.parse(write_sparkasse(self.tmp / "j.CSV", CAMT_HEADER, [camt_row("28.02.19", "-1,00", value="01.03.2019")]))
        self.assertEqual((parsed.bookings[0].booking_date, parsed.bookings[0].value_date),
                         (datetime.date(2019, 2, 28), datetime.date(2019, 3, 1)))
        self.assertFalse(parsed.identity.kind_is_certain, "no loan marker: 'giro' is only the default")
        loan = self.parse(write_sparkasse(self.tmp / "k.CSV", CAMT_HEADER, [
            camt_row("30.09.26", "-20,00", text="DARLEHENSZINSEN", purpose="Darlehenszins", account=LOAN)]))
        self.assertEqual((loan.identity.kind, loan.identity.kind_is_certain), ("loan", True))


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

    def test_consors_placeholders_quotes_and_cut_off_files(self):
        def parse(name, rows=None, data=None):
            path = write_consors(self.tmp / name, rows or [])
            if data is not None:
                path.write_bytes(data)
            return ImporterCatalog().detect(path).parse(path)
        booking = parse("a.csv", [consors_row("03.11.2026", "-1.250,00", value="n/a", purpose='Kauf "Fonds X" Sparplan')]).bookings[0]
        self.assertEqual((booking.value_date, booking.value_date_raw), (None, None), "'n/a' is no value date")
        self.assertEqual(booking.purpose, 'Kauf "Fonds X" Sparplan', "quotation marks inside a field are text")
        for purpose in ('"Fonds X" Sparplan', '"Fonds X"', '"Fonds'):
            with self.subTest(purpose=purpose), self.assertRaisesRegex(BankFileError, "Zeile 10: Anführungszeichen"):
                parse("b.csv", [consors_row("03.11.2026", "-1,00", purpose=purpose)])
        with self.assertRaisesRegex(BankFileError, "Zeile 10: 13 statt 12 Felder"):
            parse("c.csv", [consors_row("03.11.2026", "-1,00", purpose="Kauf; Sparplan")])
        whole = write_consors(self.tmp / "d.csv", [consors_row("03.11.2026", "-1,00"), consors_row("02.11.2026", "-2,00")]).read_bytes()
        last_row = len(whole) - whole.rstrip(b"\n").rfind(b"\n") - 1
        for cut in range(2, last_row):
            with self.subTest(cut=cut), self.assertRaises(BankFileError):
                parse("e.csv", data=whole[:-cut])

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
        for name, content in (("x.csv", b"Datum;Betrag\n01.01.2026;5,00\n"), ("z.csv", b"")):
            with self.subTest(name=name):
                (self.tmp / name).write_bytes(content)
                with self.assertRaisesRegex(BankFileError, "unbekanntes Dateiformat"):
                    ImporterCatalog().detect(self.tmp / name)

    def test_pdf_is_detected_as_pdf_importer_and_a_broken_one_is_refused(self):
        broken = self.tmp / "y.pdf"
        broken.write_bytes(b"%PDF-1.4\x00\xff")
        importer = ImporterCatalog().detect(broken)
        self.assertEqual(importer.FORMAT, "sparkasse_pdf_statement")
        self.assertEqual(ImporterCatalog().content_rank("sparkasse_pdf_statement"), 10)
        with self.assertRaises(BankFileError):
            importer.parse(broken)

    def test_iban_helpers(self):
        self.assertTrue(Iban.is_valid("DE89370400440532013000"))   # the textbook example IBAN
        self.assertFalse(Iban.is_valid("DE89370400440532013001"))
        self.assertEqual(Iban.from_german("37040044", "532013000"), "DE89370400440532013000")
        self.assertEqual(Iban.german_account_number("DE89370400440532013000"), "532013000")
        self.assertEqual(Iban.normalize(" de89 3704 0044 0532 0130 00 "), "DE89370400440532013000")
