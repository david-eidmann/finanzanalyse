import datetime as dt
import unittest

from support.scratch_dirs import TempDirTestCase

from finanzanalyse.analysis.analysis_error import AnalysisError
from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.intermediary_catalog import IntermediaryCatalog
from finanzanalyse.core.errors import FinanzError


def booking(name="", purpose="", text="FOLGELASTSCHRIFT", cid=None):
    return Booking(id=1, account_id=1, account_kind="giro", booking_date=dt.date(2025, 1, 2), amount_cents=-100,
                   booking_text=text, purpose=purpose, counterparty_name=name, creditor_id=cid)


class DefaultCatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = IntermediaryCatalog.default()

    def merchant(self, b):
        i = self.catalog.find(b)
        m = i.merchant(b)
        return i.key, (m.spelling if m else None)

    def test_paypal_purpose(self):
        b = booking("PayPal Europe S.a.r.l. et Cie S.C.A",
                    "1012345678901/PP.1234.PP/. Musterhandel GmbH, Ihr Einkauf bei Musterhandel GmbH")
        self.assertEqual(("paypal", "Musterhandel GmbH"), self.merchant(b))

    def test_paypal_article_suffix_and_refund(self):
        self.assertEqual(("paypal", "Musterbucht S.a r.l."), self.merchant(booking(
            "PayPal Europe", "1012345678901/. Musterbucht S.a r.l., Ihr Einkauf bei Musterbucht S.a r.l., Artikel-")))
        self.assertEqual(("paypal", "Muster GmbH . Co. KG"), self.merchant(booking(
            "PayPal Europe", ". Muster GmbH . Co. KG, Ihr Einkauf bei Muster GmbH . Co. KG/ABBUCHUNG VOM PAYPAL-KONTO",
            text="GUTSCHR. UEBERWEISUNG")))

    def test_paypal_empty_merchant_unresolved(self):
        self.assertEqual(("paypal", None), self.merchant(booking("PayPal Europe", "1012345678901 PP.1234.PP . , Ihr Einkauf bei")))

    def test_paypal_by_creditor_id(self):
        self.assertEqual("paypal", self.catalog.find(booking("Irgendwer", cid="LU96ZZZ0000000000000000058")).key)

    def test_amazon_services(self):
        name = "AMAZON DIGITAL GERMANY GMBH"
        self.assertEqual(("amazon", "Prime Video Channels"), self.merchant(booking(name, "D01-1234567 Prime Video Channels X1")))
        self.assertEqual(("amazon", "Prime"), self.merchant(booking("AMAZON EU S.A R.L.", "D01-1234567 AMZNPrime DE X1")))
        self.assertEqual(("amazon", "Marketplace"), self.merchant(booking("AMAZON PAYMENTS EUROPE S.C.A.", "123-4567 AMZN Mktp DE X1")))

    def test_card_prefixes(self):
        self.assertEqual(("sumup", "Musterbaecke"), self.merchant(booking("SumUp .Musterbaecke/Musterstr 2/Musterstadt/DE/0",
                                                                          text="KARTENZAHLUNG")))
        self.assertEqual(("mollie", "MUSTERSHOP GMBH"), self.merchant(booking("MOLLIE .MUSTERSHOP GMBH/x/y/DE/0")))
        self.assertEqual(("paypal", "MUSTERSHOP"), self.merchant(booking("PAYPAL *MUSTERSHOP", text="KARTENZAHLUNG")))
        self.assertEqual(("klarna", "Mustershop"), self.merchant(booking("Klarna*Mustershop")))
        self.assertEqual(("visa", "MUSTERSHOP"), self.merchant(booking("VISA MUSTERSHOP", text="KARTENZAHLUNG")))

    def test_acquirer_only_for_card_payments(self):
        card = booking("Landesbank Hessen-Thuringen Girozentrale", "2025-01-02T10:00 Debitk.0 2027-12", text="KARTENZAHLUNG")
        self.assertEqual(("kartenzahlung", None), self.merchant(card))
        self.assertIsNone(self.catalog.find(booking("Landesbank Hessen-Thuringen Girozentrale", text="GUTSCHR. UEBERWEISUNG")))

    def test_ordinary_payee_not_recognised(self):
        self.assertIsNone(self.catalog.find(booking("Musterstrom GmbH", "Abschlag Januar")))


class StrictLoadingTest(TempDirTestCase):
    def load(self, text):
        path = self.tmp / "zwischen.toml"
        path.write_text(text, encoding="utf-8")
        return IntermediaryCatalog.load(path)

    def assert_error(self, text, *parts):
        with self.assertRaises(AnalysisError) as ctx:
            self.load(text)
        self.assertIsInstance(ctx.exception, FinanzError)
        for part in ("zwischen.toml", *parts):
            self.assertIn(part, str(ctx.exception))

    def test_valid_file(self):
        catalog = self.load('[[intermediary]]\nkey = "muster"\nlabel = "Musterpay"\nname = "^musterpay"\n'
                            'purpose_merchant = [\'bei (?P<merchant>.+)$\']\n')
        b = booking("Musterpay Europe", "Einkauf bei Musterladen")
        self.assertEqual("Musterladen", catalog.find(b).merchant(b).spelling)

    def test_broken_toml(self):
        self.assert_error("[[intermediary]\nkey=", "kein gültiges TOML")

    def test_unknown_key(self):
        self.assert_error('[[intermediary]]\nkey = "m"\nlabel = "M"\nname = "m"\nnmae = "x"\n', "intermediary[0]", "nmae")

    def test_invalid_regex_names_key(self):
        self.assert_error('[[intermediary]]\nkey = "m"\nlabel = "M"\nname = "(m"\n', "intermediary 'm'", "name")

    def test_merchant_group_required(self):
        self.assert_error('[[intermediary]]\nkey = "m"\nlabel = "M"\nname = "m"\npurpose_merchant = ["bei (.+)"]\n',
                          "purpose_merchant", "merchant")

    def test_missing_label_and_recognition(self):
        self.assert_error('[[intermediary]]\nkey = "m"\nname = "m"\n', "label")
        self.assert_error('[[intermediary]]\nkey = "m"\nlabel = "M"\n', "name")

    def test_duplicate_key(self):
        entry = '[[intermediary]]\nkey = "m"\nlabel = "M"\nname = "m"\n'
        self.assert_error(entry + entry, "doppelt", "m")

    def test_bad_service(self):
        self.assert_error('[[intermediary]]\nkey = "m"\nlabel = "M"\nname = "m"\nservices = [{ pattern = "x" }]\n',
                          "services[0]")

    def test_unknown_top_level(self):
        self.assert_error('[intermediaries]\nkey = "m"\n', "intermediaries")


if __name__ == "__main__":
    unittest.main()
