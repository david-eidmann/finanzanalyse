"""Gunnar's own (sent) mails for 'dokumente mailtexte': a recipient whose domain alone makes a mail finance
relevant (the mail module's FinanceRuleSet.domain_class) makes his mail a finance mail, and 'an:' entries of a
correspondent list count only for the recipients of his own mails - incoming mail stays untouched."""
import unittest
from dataclasses import replace
from types import SimpleNamespace

from documents.mailtext.catalog_samples import CatalogSamples as S
from papierkram.core.config import Config
from papierkram.documents.mailsource.address_exclusion import AddressExclusion
from papierkram.documents.mailtext.correspondent_list import CorrespondentList
from papierkram.documents.mailtext.mail_text_error import MailTextError
from papierkram.documents.mailtext.mail_text_rules import MailTextRules
from papierkram.documents.mailtext.mail_text_selection import MailTextSelection
from papierkram.mail.finance_rule_set import FinanceRuleSet

FINANCE = FinanceRuleSet({
    "min_score": 3, "high_score": 6,
    "weights": {"domain": 4, "subject": 3, "attachment": 2, "body": 1, "penalty": -3},
    "class": [{"name": "versicherung", "domains": ["versicherer.example"], "keywords": ["Police"]},
              {"name": "vertrag", "domains": ["kaufhaus.example"], "domain_weight": 2, "keywords": ["Bestellung"]}],
    "exclude": {"domains": ["rundbrief.versicherer.example"], "subject_keywords": []},
}, "erfunden", "fp")


def judge(rules, entry):
    return MailTextSelection(rules, AddressExclusion(()), S.folders(), frozenset()).judge(entry, rules.is_own(entry))


class FinanceRecipientTest(unittest.TestCase):
    """B: the finance pre-filter's sender rule, applied to the recipients of Gunnar's own mail"""
    def setUp(self):
        self.rules = replace(S.rules(), finance_rules=FINANCE)

    def test_own_mail_to_a_finance_domain_is_correspondence(self):
        for to in ("Service <service@versicherer.example>", "freund@privat.example, team@koeln.versicherer.example"):
            with self.subTest(to):
                entry = S.own("Fragen zu meinen Unterlagen", to=to)
                self.assertEqual("versicherung", self.rules.finance_recipient(entry))
                self.assertEqual((None, "korrespondenz"), judge(self.rules, entry))

    def test_a_subject_kind_keeps_its_name(self):
        self.assertEqual((None, "kuendigung"), judge(self.rules, S.own("Kündigung", to="service@versicherer.example")))

    def test_shops_and_excluded_domains_do_not_count(self):
        for to in ("bestellung@kaufhaus.example", "x@rundbrief.versicherer.example", "freund@privat.example"):
            with self.subTest(to):
                entry = S.own("Fragen zu meinen Unterlagen", to=to)
                self.assertIsNone(self.rules.finance_recipient(entry))
                self.assertEqual(("keine_regel", ""), judge(self.rules, entry))

    def test_incoming_mail_is_untouched(self):
        entry = S.mail("Fragen zu Ihren Unterlagen", sender="freund@privat.example",
                       to="gunnar@example.de, service@versicherer.example")
        self.assertEqual(("keine_regel", ""), judge(self.rules, entry))

    def test_without_finance_rules_nothing_changes(self):
        entry = S.own("Fragen zu meinen Unterlagen", to="service@versicherer.example")
        self.assertEqual(("keine_regel", ""), judge(S.rules(), entry))

    def test_load_reads_the_mail_modules_rules(self):
        rules = MailTextRules.load(SimpleNamespace(config=Config.from_dict({})))
        self.assertIsInstance(rules.finance_rules, FinanceRuleSet)


class OwnRecipientCorrespondentTest(unittest.TestCase):
    """A: 'an:' entries count only for To/Cc of a mail Gunnar wrote"""
    def setUp(self):
        self.rules = replace(S.rules(), private_correspondents=CorrespondentList(
            ["an:vermittler.example", "an:berater@kanzlei.example", "!an-nie@vermittler.example"]))

    def test_own_mail_to_the_address_is_taken_whatever_the_subject(self):
        for subject in ("Kurze Frage", "Angebot", "Ihr Paket ist unterwegs"):
            with self.subTest(subject):
                self.assertEqual((None, "korrespondent_privat_an"),
                                 judge(self.rules, S.own(subject, to="Büro <buero@team.vermittler.example>")))
        self.assertEqual(("korrespondent_privat_an", "an:berater@kanzlei.example"),
                         self.rules.correspondent(S.own("Termin", to="Berater@Kanzlei.example"), own=True))

    def test_incoming_mail_of_the_address_is_not_taken(self):
        for entry in (S.mail("Kurze Frage", sender="buero@vermittler.example"),
                      S.mail("Kurze Frage", sender="freund@privat.example", to="gunnar@example.de, buero@vermittler.example")):
            with self.subTest(entry.from_addr):
                self.assertEqual(("keine_regel", ""), judge(self.rules, entry))

    def test_exception_wins(self):
        self.assertEqual(("keine_regel", ""), judge(self.rules, S.own("Kurze Frage", to="an-nie@vermittler.example")))

    def test_generic_list_suffix(self):
        rules = replace(S.rules(), correspondents=CorrespondentList(["an:vermittler.example"]))
        self.assertEqual(("korrespondent_an", "an:vermittler.example"),
                         rules.correspondent(S.own("Frage", to="a@vermittler.example"), own=True))
        self.assertIsNone(rules.correspondent(S.own("Frage", to="a@vermittler.example")))      # own not given

    def test_bad_syntax_fails(self):
        for entry in ("an:", "an:kein eintrag", "!an:vermittler.example"):
            with self.subTest(entry), self.assertRaises(MailTextError) as caught:
                CorrespondentList([entry], "settings.toml [mailtexte] korrespondenten")
            self.assertIn(repr(entry), str(caught.exception))


if __name__ == "__main__":
    unittest.main()
