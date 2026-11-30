"""Selection by correspondent (regeln/mailtexte.toml [korrespondenten], settings.toml [mailtexte]
korrespondenten): taken whatever the subject says, on either side of the mail, behind the exclusions."""
import copy
import tomllib
import unittest
from dataclasses import replace
from types import SimpleNamespace

from documents.mailtext.catalog_samples import RULES_FILE, CatalogSamples as S
from papierkram.core.config import Config
from papierkram.documents.mailsource.address_exclusion import AddressExclusion
from papierkram.documents.mailtext.correspondent_list import CorrespondentList
from papierkram.documents.mailtext.mail_text_error import MailTextError
from papierkram.documents.mailtext.mail_text_rules import MailTextRules
from papierkram.documents.mailtext.mail_text_selection import MailTextSelection

PRIVATE = ["planungsbuero.example", "beraterin@bank.example", "!rundbrief@planungsbuero.example"]


class CorrespondentSelectionTest(unittest.TestCase):
    def setUp(self):
        self.rules = replace(S.rules(), private_correspondents=CorrespondentList(PRIVATE))

    def judge(self, entry, rules=None, addresses=()):
        rules = rules or self.rules
        return MailTextSelection(rules, AddressExclusion(addresses), frozenset()).judge(entry, rules.is_own(entry))

    def test_listed_correspondent_is_taken_whatever_the_subject(self):
        for subject in ("Fenster und Türen", "Angebot Dachfenster", "Ihr Paket ist unterwegs"):  # none, ad, versand
            with self.subTest(subject):
                self.assertEqual((None, "korrespondent_privat"),
                                 self.judge(S.mail(subject, sender="ing@planungsbuero.example")))
        self.assertEqual((None, "korrespondent_privat"),
                         self.judge(S.mail("Termin", sender="berater@team.planungsbuero.example")))  # sub-domain
        self.assertEqual((None, "korrespondent_privat"),
                         self.judge(S.mail("Ihre Finanzierung", sender="Beraterin@Bank.example")))
        self.assertEqual(("keine_regel", ""), self.judge(S.mail("Ihre Finanzierung", sender="info@bank.example")))

    def test_a_subject_kind_that_takes_keeps_its_name(self):
        self.assertEqual((None, "rechnung_beleg"),
                         self.judge(S.mail("Ihre Rechnung 12", sender="ing@planungsbuero.example")))

    def test_correspondent_on_the_to_side(self):
        own = S.own("Fotos von der Baustelle", to="Ing <ing@planungsbuero.example>")
        cc = S.mail("Fotos von der Baustelle", sender="freund@privat.example",
                    to="gunnar@example.de, ing@planungsbuero.example")
        for entry in (own, cc):
            self.assertEqual((None, "korrespondent_privat"), self.judge(entry))

    def test_exclusions_still_win(self):
        self.assertEqual(("werbung", ""), self.judge(S.mail("Neues aus dem Büro", sender="x@news.planungsbuero.example")))
        self.assertEqual(("keine_regel", ""),
                         self.judge(S.mail("Rundbrief Herbst", sender="rundbrief@planungsbuero.example")))
        self.assertEqual(("adresse_ausgeschlossen", ""),
                         self.judge(S.mail("Termin", sender="ing@planungsbuero.example"),
                                    addresses=["ing@planungsbuero.example"]))

    def test_hold_back_holds_a_correspondent_conversation(self):
        entry = S.mail("Lohnabrechnung Bauhelfer", sender="ing@planungsbuero.example")
        plan = S.plan([entry], rules=self.rules)
        self.assertEqual([], list(plan.conversations))
        self.assertEqual(1, len(plan.held_back))

    def test_rule_is_recorded(self):
        entries = [S.mail("Fenster", sender="ing@planungsbuero.example", date="2026-02-01T10:00:00"),
                   S.mail("Ihre Rechnung 7", sender="shop@kleinladen.example", date="2026-02-02T10:00:00")]
        plan = S.plan(entries, rules=self.rules)
        self.assertEqual({"korrespondent_privat": 1, "rechnung_beleg": 1}, plan.counts.by_rule)
        self.assertEqual({("korrespondent_privat",), ("rechnung_beleg",)}, {c.rules for c in plan.conversations})

    def test_empty_lists_behave_as_before(self):
        rules = replace(S.rules(), correspondents=CorrespondentList())
        entry = S.mail("Fenster und Türen", sender="ing@planungsbuero.example")
        self.assertEqual(("keine_regel", ""), self.judge(entry, rules=rules))


class CorrespondentSettingsTest(unittest.TestCase):
    def test_private_list_is_read_from_settings(self):
        ctx = SimpleNamespace(config=Config.from_dict({"mailtexte": {"korrespondenten": PRIVATE}}))
        rules = MailTextRules.load(ctx)
        self.assertEqual(tuple(PRIVATE), rules.private_correspondents.entries)
        entry = S.mail("Fenster", sender="ing@planungsbuero.example")
        self.assertEqual(("korrespondent_privat", "planungsbuero.example"), rules.correspondent(entry))

    def test_missing_table_is_an_empty_list(self):
        rules = MailTextRules.load(SimpleNamespace(config=Config.from_dict({})))
        self.assertFalse(rules.private_correspondents)

    def test_wrong_settings_fail_closed(self):
        for section, named in (({"korrespondenten": "firma.example"}, "Liste"),
                               ({"korrespondent": []}, "unbekannte Schlüssel"),
                               ({"korrespondenten": ["kein eintrag"]}, "kein eintrag")):
            with self.subTest(named), self.assertRaises(MailTextError) as caught:
                CorrespondentList.from_config(Config.from_dict({"mailtexte": section}))
            self.assertIn(named, str(caught.exception))

    def test_rules_file_table_is_strict(self):
        data = tomllib.loads(RULES_FILE.read_text(encoding="utf-8"))
        missing = copy.deepcopy(data)
        del missing["korrespondenten"]
        wrong = copy.deepcopy(data)
        wrong["korrespondenten"]["adressen"] = ["@"]
        for broken, named in ((missing, "korrespondenten"), (wrong, "'@'")):
            with self.subTest(named), self.assertRaises(MailTextError) as caught:
                MailTextRules.from_data(broken)
            self.assertIn(named, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
