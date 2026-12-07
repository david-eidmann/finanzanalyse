"""Selection of mail texts (rule 2 from regeln/mailtexte.toml) and the strict rules loader."""
import copy
import tomllib
import unittest

from documents.mailtext.catalog_samples import RULES_FILE, CatalogSamples as S
from papierkram.documents.mailsource.address_exclusion import AddressExclusion
from papierkram.documents.mailtext.mail_text_error import MailTextError
from papierkram.documents.mailtext.mail_text_rules import MailTextRules
from papierkram.documents.mailtext.mail_text_selection import MailTextSelection


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.rules = S.rules()

    def reason(self, entry, archived=(), addresses=()):
        selection = MailTextSelection(self.rules, AddressExclusion(addresses), S.folders(), frozenset(archived))
        return selection.reason(entry, self.rules.is_own(entry))

    def test_kind_table(self):
        order = S.mail("Bestellbestätigung Nr. 4711", sender="shop@kleinladen.example")
        cases = [
            ("Austritt aus dem Verein", S.mail("Austritt aus dem Verein", sender="vorstand@imkerverein.example"), None),
            ("Bestellbestätigung kleiner Laden", order, None),
            ("dieselbe von Massenabsender", S.mail("Bestellbestätigung Nr. 4711", sender="bestellung@amazon.de"),
             "massenabsender"),
            ("Gunnars Antwort an Massenabsender", S.own("Re: Ihre Bestellung bei Amazon", to="kundenservice@amazon.de"),
             None),
            ("Werbung", S.mail("Newsletter: 20% auf alles"), "werbung"),
            ("Versand", S.mail("Ihr Paket ist unterwegs"), "versand"),
            ("Rechnung vom Werbeabsender", S.mail("Ihre Rechnung", sender="x@news.laden.example"), "werbung"),
            ("Kündigung vom Werbeabsender (stark)", S.mail("Ihre Kündigung", sender="x@news.laden.example"), None),
            ("Finanzantwort", S.mail("AW: Frage zu meinem Konto", sender="berater@bank.example", finance="bank"), None),
            ("ohne Regel", S.mail("Urlaubsfotos"), "keine_regel"),
            ("gelöscht", S.mail("Ihre Rechnung", deleted=True), "geloescht"),
        ]
        for label, entry, expected in cases:
            with self.subTest(label):
                self.assertEqual(expected, self.reason(entry))
        finance_reply = cases[8][1]
        selection = MailTextSelection(self.rules, AddressExclusion(()), S.folders(), frozenset())
        self.assertEqual(("korrespondenz", True), selection.kind_of(finance_reply, False))
        self.assertEqual("anhang_im_archiv", self.reason(order, archived={order.message_key}))

    def test_excluded_address_is_dropped_whether_sender_or_recipient(self):
        incoming = S.mail("Ihre Rechnung", sender="info@firma.example")
        outgoing = S.own("Rechnung 12", to="Kunde <kunde@kunde.example>, info@firma.example")
        for entry in (incoming, outgoing):
            self.assertEqual("adresse_ausgeschlossen", self.reason(entry, addresses=["info@firma.example"]))
        self.assertIsNone(self.reason(incoming, addresses=["it@firma.example"]))   # whole address only


class RulesFileTest(unittest.TestCase):
    def setUp(self):
        self.data = tomllib.loads(RULES_FILE.read_text(encoding="utf-8"))

    def test_shipped_file_loads(self):
        rules = MailTextRules.from_file(RULES_FILE)
        self.assertEqual(120, rules.pause_days)
        self.assertEqual("kuendigung", rules.kinds[0].name)
        self.assertIn("*lohn*", rules.hold_subjects)

    def test_strict(self):
        broken = []
        data = copy.deepcopy(self.data)
        data["gespraech"]["pausen"] = 3
        broken.append(("unbekannter Schlüssel", data, "pausen"))
        data = copy.deepcopy(self.data)
        del data["zurueckhalten"]["konten"]
        broken.append(("fehlender Schlüssel", data, "konten"))
        data = copy.deepcopy(self.data)
        data["art"][1]["betreff"] = ["mahnung(", "inkasso"]
        broken.append(("regulärer Ausdruck", data, "mahnung("))
        data = copy.deepcopy(self.data)
        data["art"][0]["massenabsender"] = "manchmal"
        broken.append(("massenabsender", data, "manchmal"))
        for label, data, named in broken:
            with self.subTest(label), self.assertRaises(MailTextError) as caught:
                MailTextRules.from_data(data)
            self.assertIn(named, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
