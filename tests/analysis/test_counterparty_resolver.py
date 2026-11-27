import datetime as dt
import itertools
import random
import unittest

from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.counterparty_resolver import CounterpartyResolver

IBAN_A = "DE02120300000000202051"
IBAN_B = "DE02100100100006820101"
IBAN_C = "DE88100900001234567892"
IBAN_ACQ = "DE12500105170648489890"
CID_A = "DE98ZZZ09999999999"

_ids = itertools.count(1)


def bk(name="", iban=None, cid=None, purpose="", text="FOLGELASTSCHRIFT", amount=-1000, day=1, account_kind="giro",
       transfer=None):
    return Booking(id=next(_ids), account_id=1, account_kind=account_kind, booking_date=dt.date(2024, 1, day),
                   amount_cents=amount, booking_text=text, purpose=purpose, counterparty_name=name,
                   counterparty_iban=iban, creditor_id=cid, transfer_account_id=transfer,
                   transfer_account_kind="loan" if transfer else None)


PAYPAL = "PayPal Europe S.a.r.l. et Cie S.C.A"


def paypal(merchant, amount=-500):
    return bk(PAYPAL, "LU89751000135104200E", "LU96ZZZ0000000000000000058",
              f"1012345678901/PP.1234.PP/. {merchant}, Ihr Einkauf bei {merchant}", amount=amount)


class SpecialCasesTest(unittest.TestCase):
    def test_own_account(self):
        b1, b2 = bk("Max Mustermann", IBAN_A, transfer=7), bk("Max Mustermann", IBAN_A, transfer=8)
        r = CounterpartyResolver([b1, b2], own_account_names={7: "Musterdarlehen"})
        self.assertEqual(("own:7", "Musterdarlehen", "own_account"), (r.resolve(b1).key, r.resolve(b1).name, r.resolve(b1).basis))
        self.assertEqual("Eigenes Konto", r.resolve(b2).name)

    def test_security_on_clearing_account(self):
        b1 = bk(purpose="SPARPLAN 1234567890123 Kauf WKN: A0B1C2 MUSTER-FONDS 1C", text="Effekten", account_kind="clearing")
        b2 = bk(purpose="MUSTER-FONDS 1C WKN: A0B1C2", text="Effekten", account_kind="clearing")
        r = CounterpartyResolver([b1, b2])
        self.assertEqual(("wkn:A0B1C2", "security", "MUSTER-FONDS 1C"), (r.resolve(b1).key, r.resolve(b1).basis, r.resolve(b1).name))
        self.assertEqual("wkn:A0B1C2", r.resolve(b2).key)

    def test_bank_itself(self):
        b1 = bk(text="ENTGELTABSCHLUSS", purpose="Abrechnung 30.09.2024")
        b2 = bk(iban="0000000000", text="ENTGELTABSCHLUSS")
        b3 = bk(iban="9100000001", text="DARLEHENSZINSEN", account_kind="loan")
        r = CounterpartyResolver([b1, b2, b3])
        self.assertEqual(("bank:entgeltabschluss", "Bank (Entgeltabschluss)", "bank"),
                         (r.resolve(b1).key, r.resolve(b1).name, r.resolve(b1).basis))
        self.assertEqual("bank:entgeltabschluss", r.resolve(b2).key)
        self.assertEqual("bank:darlehenszinsen", r.resolve(b3).key)


class IntermediaryTest(unittest.TestCase):
    def test_paypal_merchant_variants_meet(self):
        bs = [paypal("EBAY"), paypal("eBay S.a r.l."), paypal("Muster Payment Ireland Limited"),
              paypal("Muster Payment Ireland Ltd."), paypal("Musterladen GmbH", amount=700)]
        r = CounterpartyResolver(bs)
        self.assertEqual(r.resolve(bs[0]).key, r.resolve(bs[1]).key)
        self.assertEqual("via:paypal:ebay", r.resolve(bs[0]).key)
        self.assertEqual(r.resolve(bs[2]).key, r.resolve(bs[3]).key)
        cp = r.resolve(bs[4])
        self.assertEqual(("via:paypal:musterladen", "intermediary", "PayPal", True, "Musterladen GmbH"),
                         (cp.key, cp.basis, cp.via, cp.resolved, cp.name))

    def test_paypal_without_merchant_unresolved(self):
        b = bk(PAYPAL, purpose="1012345678901/PP.1234.PP/. , Ihr Einkauf bei")
        cp = CounterpartyResolver([b]).resolve(b)
        self.assertEqual(("int:paypal", False, "PayPal"), (cp.key, cp.resolved, cp.via))

    def test_card_acquirer(self):
        b = bk("SG-VR Payment GmbH", IBAN_ACQ, text="KARTENZAHLUNG", purpose="2024-01-01T10:00 Debitk.0 2027-12")
        cp = CounterpartyResolver([b]).resolve(b)
        self.assertEqual(("int:kartenzahlung", False, "Kartenzahlung (Händler unbekannt)"), (cp.key, cp.resolved, cp.via))

    def test_amazon_services_separate(self):
        bs = [bk("AMAZON PAYMENTS EUROPE S.C.A.", IBAN_A, purpose="123-4567890-1234567 AMZN Mktp DE X1Y2"),
              bk("AMAZON EU S.A R.L., NIEDERLASSUNG DEUTSCHLAND", IBAN_B, purpose="123-4567890-1234567 Amazon.de X1"),
              bk("AMAZON DIGITAL GERMANY GMBH", IBAN_C, purpose="D01-4567890-1234567 Prime Video Channels X1")]
        r = CounterpartyResolver(bs)
        self.assertEqual(["via:amazon:marketplace", "via:amazon:marketplace", "via:amazon:prime video channels"],
                         [r.resolve(b).key for b in bs])

    def test_sumup_prefix(self):
        b = bk("SumUp .Musterbaeckerei/Musterstr 2/Musterstadt/DE/0", IBAN_ACQ, text="KARTENZAHLUNG")
        cp = CounterpartyResolver([b]).resolve(b)
        self.assertEqual(("via:sumup:musterbackerei", "SumUp", "Musterbaeckerei"), (cp.key, cp.via, cp.name))


class MergingTest(unittest.TestCase):
    def payee(self):
        """one utility: old export with IBAN only, new with creditor id, a card payment with location noise"""
        return [bk("MUSTERSTROM GMBH", IBAN_A, day=1),
                bk("Musterstrom GmbH                          Musterstr. 1", IBAN_A, CID_A, day=2),
                bk("Musterstrom GmbH", IBAN_A, CID_A, day=3),
                bk("VIELEN DANK MUSTERSTROM//MUSTERSTADT/DE", IBAN_ACQ, text="KARTENZAHLUNG", day=4)]

    def test_creditor_id_iban_and_name_make_one_counterparty(self):
        bs = self.payee()
        r = CounterpartyResolver(bs)
        keys = {r.resolve(b).key for b in bs}
        self.assertEqual({f"cid:{CID_A}"}, keys)
        cp = r.resolve(bs[0])
        self.assertEqual(("creditor_id", "Musterstrom GmbH"), (cp.basis, cp.name))
        self.assertTrue(cp.matches(f"iban:{IBAN_A}"))
        self.assertTrue(cp.matches("name:musterstrom"))

    def test_aggregator_iban_does_not_glue_unrelated_payees(self):
        bs = [bk("CAFE MUSTERECK GIR 69000001//MUSTERSTADT/DE", IBAN_ACQ, text="KARTENZAHLUNG"),
              bk("CAFE MUSTERECK FIL. 24 GIR 69000002//NACHBARORT/DE", IBAN_ACQ, text="KARTENZAHLUNG"),
              bk("BEISPIEL BAUSTOFFE GIR 69000003//MUSTERSTADT/DE", IBAN_ACQ, text="KARTENZAHLUNG"),
              bk("PARKHAUS BEISPIEL//MUSTERSTADT/DE", IBAN_ACQ, text="KARTENZAHLUNG"),
              bk("Beispiel Baustoffe GmbH & Co. KG", IBAN_B, text="ONLINE-UEBERWEISUNG")]
        r = CounterpartyResolver(bs)
        self.assertEqual(r.resolve(bs[0]).key, r.resolve(bs[1]).key)
        self.assertEqual("name:cafe mustereck", r.resolve(bs[0]).key)
        self.assertEqual(3, len({r.resolve(b).key for b in bs[:4]}))
        self.assertEqual(f"iban:{IBAN_B}", r.resolve(bs[2]).key)        # same name as the own-IBAN transfer
        self.assertEqual(r.resolve(bs[2]).key, r.resolve(bs[4]).key)
        self.assertTrue(any("Sammelkonto" in line for line in r.explain(bs[3])))

    def test_shared_creditor_id_of_unrelated_companies_not_glued(self):
        cid = "DE77ZZZ00000012345"
        bs = [bk("MUSTERTANK DANKT FUER IHREN KAUF.", IBAN_A, cid, text="SEPA-ELV-LASTSCHRIFT"),
              bk("BEISPIELHOLZ GMBH", IBAN_B, cid, text="SEPA-ELV-LASTSCHRIFT")]
        r = CounterpartyResolver(bs)
        self.assertNotEqual(r.resolve(bs[0]).key, r.resolve(bs[1]).key)
        self.assertEqual(f"iban:{IBAN_A}", r.resolve(bs[0]).key)

    def test_spelling_variants_on_one_iban(self):
        bs = [bk("Holz-Musterläger GmbH", IBAN_A), bk("HOLZMUSTERLAEGER GMBH", IBAN_C),
              bk("Holz-Musterl�ger GmbH", IBAN_B), bk("Verein Groß-Musterstadt e.V.", IBAN_B, day=2)]
        bs.append(bk("Verein Gros-Musterstadt e.V.", "DE89370400440532013000"))
        r = CounterpartyResolver(bs)
        self.assertEqual(1, len({r.resolve(b).key for b in bs[:3]}), [r.resolve(b).key for b in bs])
        self.assertEqual(r.resolve(bs[3]).key, r.resolve(bs[4]).key)

    def test_display_prefers_proper_casing(self):
        bs = [bk("VIELEN DANK MUSTERMARKT MEIER//MUSTERSTADT/DE", IBAN_A) for _ in range(5)]
        bs.append(bk("MUSTERMARKT Meier/Musterweg 5a/Musterstadt/DE", IBAN_A))
        self.assertEqual("Mustermarkt Meier", CounterpartyResolver(bs).resolve(bs[0]).name)

    def test_order_independent(self):
        bs = self.payee() + [paypal("EBAY"), bk("Erika Beispiel", IBAN_C), bk("ERIKA BEISPIEL", IBAN_B),
                             bk("Hans Muster", IBAN_C)]
        expected = {b.id: CounterpartyResolver(bs).resolve(b).key for b in bs}
        for seed in range(5):
            shuffled = bs[:]
            random.Random(seed).shuffle(shuffled)
            r = CounterpartyResolver(shuffled)
            self.assertEqual(expected, {b.id: r.resolve(b).key for b in bs})

    def test_unknown_booking_resolved_with_built_knowledge(self):
        r = CounterpartyResolver(self.payee())
        later = bk("MUSTERSTROM GMBH", "DE89370400440532013000", day=20)
        self.assertEqual(f"cid:{CID_A}", r.resolve(later).key)
        stranger = bk("Neuer Laden", "DE89370400440532013000", day=21)
        cp = r.resolve(stranger)
        self.assertEqual(("iban:DE89370400440532013000", "iban", "Neuer Laden"), (cp.key, cp.basis, cp.name))
        self.assertNotIn(cp.key, {c.key for c in r.counterparties()})

    def test_counterparties_and_explain(self):
        bs = self.payee() + [paypal("EBAY"), bk(text="ENTGELTABSCHLUSS")]
        r = CounterpartyResolver(bs)
        keys = [c.key for c in r.counterparties()]
        self.assertEqual(sorted(keys), keys)
        self.assertEqual(3, len(keys))
        lines = r.explain(bs[0])
        self.assertTrue(any("Gläubiger-ID" in line or "IBAN" in line for line in lines))
        self.assertIn(f"cid:{CID_A}", lines[-1])
        self.assertTrue(any("PayPal" in line for line in r.explain(bs[4])))


if __name__ == "__main__":
    unittest.main()
