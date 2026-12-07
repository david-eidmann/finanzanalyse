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
        return MailTextSelection(rules, AddressExclusion(addresses), S.folders(), frozenset()).judge(entry, rules.is_own(entry))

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


class SenderOnlyCorrespondentTest(unittest.TestCase):
    """'von:' entries: only the sender (From) counts - the sent mail of one of Gunnar's own mailboxes"""
    BOX = "buero@familienbetrieb.example"

    def setUp(self):
        self.rules = replace(S.rules(), private_correspondents=CorrespondentList(
            ["von:" + self.BOX, "von:werkstatt.example", "!von-nie@werkstatt.example"]))

    def judge(self, entry):
        return MailTextSelection(self.rules, AddressExclusion(()), S.folders(), frozenset()).judge(entry, self.rules.is_own(entry))

    def test_sent_from_the_address_is_taken_whatever_the_subject(self):
        for subject in ("Fenster und Türen", "Angebot Dachfenster", "Ihr Paket ist unterwegs"):
            with self.subTest(subject):
                self.assertEqual((None, "korrespondent_privat_von"),
                                 self.judge(S.mail(subject, sender=f"Büro <{self.BOX}>", to="kunde@privat.example")))
        self.assertEqual(("korrespondent_privat_von", "von:" + self.BOX),
                         self.rules.correspondent(S.mail("Termin", sender=self.BOX.upper())))

    def test_mail_received_at_the_address_is_not_taken(self):
        for entry in (S.mail("Fenster und Türen", sender="kunde@privat.example", to=self.BOX),
                      S.mail("Fenster und Türen", sender="kunde@privat.example", to=f"x@privat.example, {self.BOX}"),
                      S.mail("Fenster und Türen", sender="kunde@privat.example", to="lager@werkstatt.example")):
            with self.subTest(entry.to_addrs):
                self.assertEqual(("keine_regel", ""), self.judge(entry))

    def test_domain_form_and_exception(self):
        self.assertEqual((None, "korrespondent_privat_von"),
                         self.judge(S.mail("Fenster", sender="meister@team.werkstatt.example")))
        self.assertEqual(("keine_regel", ""), self.judge(S.mail("Fenster", sender="von-nie@werkstatt.example")))

    def test_generic_list_and_plain_entries(self):
        rules = replace(S.rules(), correspondents=CorrespondentList(["von:werkstatt.example", "planungsbuero.example"]))
        self.assertEqual(("korrespondent_von", "von:werkstatt.example"),
                         rules.correspondent(S.mail("Fenster", sender="a@werkstatt.example")))
        self.assertEqual(("korrespondent", "planungsbuero.example"),
                         rules.correspondent(S.mail("Fenster", sender="a@privat.example", to="b@planungsbuero.example")))

    def test_bad_syntax_fails(self):
        for entry in ("von:", "von:kein eintrag", "!von:werkstatt.example", "von werkstatt.example"):
            with self.subTest(entry), self.assertRaises(MailTextError) as caught:
                CorrespondentList([entry], "settings.toml [mailtexte] korrespondenten")
            self.assertIn(repr(entry), str(caught.exception))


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
