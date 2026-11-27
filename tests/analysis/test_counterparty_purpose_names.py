"""Payee names read from the purpose of bookings whose statement has no name field (PDF era)."""
import datetime as dt
import itertools
import unittest

from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.counterparty_resolver import CounterpartyResolver
from finanzanalyse.analysis.name_normalizer import NameNormalizer
from finanzanalyse.analysis.purpose_payee_reader import PurposePayeeReader

IBAN_A = "DE02120300000000202051"
IBAN_B = "DE02100100100006820101"
CID_A = "DE98ZZZ09999999999"
CID_ACQ = "DE77ZZZ00000011111"
PAYPAL = "PayPal Europe S.a.r.l. et Cie S.C.A"
PAYPAL_IBAN, PAYPAL_CID = "LU89751000135104200E", "LU96ZZZ0000000000000000058"

_ids = itertools.count(1)


def bk(name="", iban=None, cid=None, purpose="", text="Basislastschrift", amount=-1000, month=1):
    return Booking(id=next(_ids), account_id=1, account_kind="giro", booking_date=dt.date(2020, month, 3),
                   amount_cents=amount, booking_text=text, purpose=purpose, counterparty_name=name,
                   counterparty_iban=iban, creditor_id=cid)


class KnownPayeeTest(unittest.TestCase):
    def test_purpose_starting_with_a_named_payee_joins_it(self):
        named = bk("Musterwerke Strom GmbH", IBAN_A, CID_A, "Abschlag 01/2023")
        old = bk(purpose="Musterwerke Strom GmbH Abschlag 05/2020 Vertrag 4711")
        r = CounterpartyResolver([named, old])
        self.assertEqual(f"cid:{CID_A}", r.resolve(old).key)
        lines = r.explain(old)
        self.assertTrue(lines[0].startswith("Name aus dem Verwendungszweck gelesen"))
        self.assertIn("Musterwerke Strom GmbH", lines[0])

    def test_stray_blanks_of_line_wraps_are_ignored(self):
        named = bk("Stadtwerke Muster-Ums tadt", IBAN_A)
        named2 = bk("Stadtwerke Muster-Umstadt", IBAN_A)
        old = bk(purpose="Stadtwerke Muster-Umst adt Wasser 2020", text="Lastschrift")
        r = CounterpartyResolver([named, named2, old])
        self.assertEqual(f"iban:{IBAN_A}", r.resolve(old).key)

    def test_longest_known_name_wins(self):
        short = bk("Muster Bahn", IBAN_A)
        long = bk("Muster Bahn Fernverkehr", IBAN_B)
        old = bk(purpose="Muster Bahn Fernverkehr Fahrschein ABC123")
        r = CounterpartyResolver([short, long, old])
        self.assertEqual(f"iban:{IBAN_B}", r.resolve(old).key)

    def test_short_or_partial_names_capture_nothing(self):
        short = bk("Kino", IBAN_A)                         # fewer letters than the minimum
        word = bk("Muster", IBAN_B)                        # matches only part of the purpose's first word
        old1 = bk(purpose="Kino Gutschein 2020", text="Überweisung online")
        old2 = bk(purpose="Musterhaus Verwaltung Miete", text="Überweisung online")
        r = CounterpartyResolver([short, word, old1, old2])
        self.assertEqual("bank:überweisung online", r.resolve(old1).key)
        self.assertEqual("bank:überweisung online", r.resolve(old2).key)

    def test_paypal_read_from_the_purpose_finds_the_merchant(self):
        named = bk(PAYPAL, PAYPAL_IBAN, PAYPAL_CID, "1012345678901/PP.1234.PP/. Musterladen, Ihr Einkauf bei Musterladen")
        old = bk(purpose="PayPal Europe S.a.r.l. et Cie S.C.A PP.1234.PP . Musterladen, Ihr Einka uf bei Musterladen "
                         "AWV-MELDEPFLICHT BEACHTEN HOTLINE BUNDESBANK: (0800) 1234-111")
        wrapped = bk(purpose="PayPal Europe S.a.r.l. et Cie S.C.A PP.1234.PP . Muster laden, Ihr Einkauf bei Muster laden")
        r = CounterpartyResolver([named, old, wrapped])
        self.assertEqual("via:paypal:musterladen", r.resolve(old).key)
        self.assertEqual("via:paypal:musterladen", r.resolve(wrapped).key)   # blanks inside the merchant


class CreditorIdTest(unittest.TestCase):
    def test_creditor_id_without_name_is_a_payee_not_the_bank(self):
        b1 = bk(cid=CID_A, purpose="Beitrag 2020 Mitglied 12", text="Lastschrift")
        b2 = bk(cid=CID_A, purpose="Beitrag 2021 Mitglied 12", text="Lastschrift")
        r = CounterpartyResolver([b1, b2])
        self.assertEqual(f"cid:{CID_A}", r.resolve(b1).key)
        self.assertEqual(r.resolve(b1).key, r.resolve(b2).key)
        self.assertIn("Gläubiger-ID", r.explain(b1)[0])

    def test_shared_acquirer_creditor_id_keeps_merchants_apart(self):
        a = bk(cid=CID_ACQ, purpose="MUSTERMARKT BIO 140514030079381 ELV6521 5609 14.05 ME0", text="Lastschrift")
        b = bk(cid=CID_ACQ, purpose="BEISPIEL TANKSTELLE 2801174602408 ELV7014 1999 28.01 ME0", text="Kartenzahlung")
        c = bk(cid=CID_ACQ, purpose="MUSTERMARKT BIO 240210490073836 ELV6521 5609 24.02 ME0", text="Kartenzahlung")
        r = CounterpartyResolver([a, b, c])
        self.assertEqual("name:mustermarkt bio", r.resolve(a).key)
        self.assertEqual(r.resolve(a).key, r.resolve(c).key)
        self.assertEqual("name:beispiel tankstelle", r.resolve(b).key)


class DelimiterTest(unittest.TestCase):
    def test_layout_delimiters(self):
        card = bk(purpose="Musterhuette//Musterdorf/AT/1 2020-09-09T18:08 Debitk.0", text="Kartenz. Fremdwährung")
        salary = bk(purpose="MUSTER LOHNSTELLE BHF Lohn/Gehalt 00123/202001", text="Lohn, Gehalt, Rente", amount=5000)
        company = bk(purpose="Beispiel Versand GmbH Rechnung 12345 Kunde 678")
        r = CounterpartyResolver([card, salary, company])
        self.assertEqual("name:musterhutte", r.resolve(card).key)
        self.assertEqual("name:muster lohnstelle bhf", r.resolve(salary).key)
        self.assertEqual("name:beispiel versand", r.resolve(company).key)
        self.assertIn("Rechtsform", r.explain(company)[0])

    def test_no_delimiter_and_no_repetition_stays_unread(self):
        b = bk(purpose="Erika Beispiel Fahrrad danke DATUM 24.06.2020, 17.47 UHR", text="Überweisung online")
        self.assertEqual("bank:überweisung online", CounterpartyResolver([b]).resolve(b).key)


class CommonHeadTest(unittest.TestCase):
    def test_repeated_head_keeps_a_payee_together(self):
        bs = [bk(purpose=f"Muster Stiftung D. Volk Stipendium {'I' * i}-2020 Adrnr 1234", text="Gutschrift Überweisung",
                 amount=30000, month=i) for i in (1, 2, 3)]
        r = CounterpartyResolver(bs)
        self.assertEqual({"name:muster stiftung d volk stipendium"}, {r.resolve(b).key for b in bs})
        self.assertIn("gemeinsame Anfang von 3 Buchungen", r.explain(bs[0])[0])

    def test_two_repetitions_are_not_enough(self):
        bs = [bk(purpose=f"Erika Beispiel Miete {i}", text="Dauerauftrag", month=i) for i in (1, 2)]
        r = CounterpartyResolver(bs)
        self.assertEqual({"bank:dauerauftrag"}, {r.resolve(b).key for b in bs})


class BankStaysBankTest(unittest.TestCase):
    def test_fees_interest_cash_are_not_read(self):
        named = bk("Siehe Anlage Verlag", IBAN_A)          # a payee whose name a fee purpose starts with
        fee = bk(purpose="siehe Anlage Verlag Nr. 1", text="Entgeltinformation")
        cash = bk(purpose="GA NR00001234 BLZ50000000 0 08.02/09.40UHR MUSTERSTADT", text="BargAuszDebitSpkGAA")
        cash2 = bk(purpose="Musterstr.//Musterstadt/DE 2022-05-21T12:08 Debitk.0", text="BargAuszDebitFremdGA")
        interest = bk(purpose="Darlehenszins", text="Darlehenszins")
        r = CounterpartyResolver([named, fee, cash, cash2, interest])
        self.assertEqual("bank:entgeltinformation", r.resolve(fee).key)
        self.assertEqual("bank:bargauszdebitspkgaa", r.resolve(cash).key)
        self.assertEqual("bank:bargauszdebitfremdga", r.resolve(cash2).key)
        self.assertEqual("bank:darlehenszins", r.resolve(interest).key)

    def test_reader_ignores_named_bookings_and_real_ibans(self):
        reader = PurposePayeeReader([bk("Musterwerke Strom", IBAN_A)], NameNormalizer())
        self.assertIsNone(reader.read(bk("Jemand", purpose="Musterwerke Strom Abschlag")))
        self.assertIsNone(reader.read(bk(iban=IBAN_B, purpose="Musterwerke Strom Abschlag")))
        self.assertEqual("known", reader.read(bk(purpose="Musterwerke Strom Abschlag")).rule)


if __name__ == "__main__":
    unittest.main()
