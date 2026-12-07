import hashlib
import unittest

from papierkram.mail.finance_filter import FinanceFilter
from papierkram.mail.finance_rule_set import FinanceRuleSet
from papierkram.mail.keyword_matcher import KeywordMatcher
from papierkram.mail.mail_error import MailError
from papierkram.mail.tokenized_text import TokenizedText
from support.scratch_dirs import TempDirTestCase

CUSTOM = {
    "min_score": 3, "high_score": 6,
    "weights": {"domain": 4, "subject": 3, "attachment": 2, "body": 1, "penalty": -3},
    "class": [{"name": "testklasse", "domains": ["versicherer-example.de", "shop"],
               "keywords": ["Police*", "Schadenmeldung", "grüne Karte"]}],
    "exclude": {"domains": ["spam.example"], "subject_keywords": ["Werbung"]},
    "signals": {"frist": ["Frist"]},
}


class ShippedRulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.filter = FinanceFilter(FinanceRuleSet.load())

    def test_insurer_price_change_is_high(self):
        v = self.filter.classify("generali.de", "Ihre Beitragsanpassung zum 01.01.2027", "",
                                 "Ihr Beitrag erhöht sich.")
        self.assertEqual((v.category, v.level), ("versicherung", "hoch"))
        self.assertIn("generali.de", v.reason)
        self.assertIn("preis", v.signals.split(","))

    def test_subdomain_of_insurer_matches(self):
        v = self.filter.classify("mail.generali.de", "Hallo", "", "")
        self.assertEqual(v.category, "versicherung")

    def test_excluded_newsletter_domain_is_irrelevant(self):
        v = self.filter.classify("github.com", "Rechnung für Ihren Vertrag, Beitragsanpassung", "rechnung.pdf", "Beitrag")
        self.assertIsNone(v.category)
        self.assertIn("github.com", v.reason)

    def test_prefix_and_whole_word_matching(self):
        rules = FinanceRuleSet.load()
        self.assertTrue(rules.classes)
        beitrag = KeywordMatcher(["Beitrag*", "Gas"])
        self.assertEqual(beitrag.first(TokenizedText("Ihre Beitragsrechnung")), "Beitrag*")
        self.assertIsNone(beitrag.first(TokenizedText("Mitgliedsbeitrag")))
        self.assertEqual(beitrag.first(TokenizedText("Das GAS ist teuer")), "Gas")
        self.assertIsNone(beitrag.first(TokenizedText("Gast im Haus")))
        # and through the shipped rules
        self.assertIsNotNone(self.filter.classify("example.org", "Beitragsrechnung", "", "").category)
        self.assertIsNone(self.filter.classify("example.org", "Gast im Haus", "", "").category)

    def test_phrase_keyword(self):
        m = KeywordMatcher(["grüne Karte", "Preis*"])
        self.assertIsNotNone(m.first(TokenizedText("die  grüne\nKarte kommt")))
        self.assertIsNone(m.first(TokenizedText("grüne Karten")))

    def test_unrelated_mail_is_irrelevant(self):
        v = self.filter.classify("example.com", "Grüße vom Wochenende", "", "Das Wetter war schön.")
        self.assertIsNone(v.category)
        self.assertEqual(v.score, 0)


class CustomRulesTest(TempDirTestCase):
    def rules(self, data=CUSTOM):
        return FinanceRuleSet(data, "test", "fp1")

    def test_domain_plus_keyword_scores(self):
        f = FinanceFilter(self.rules())
        v = f.classify("versicherer-example.de", "Police 123", "", "")
        self.assertEqual((v.category, v.level, v.score), ("testklasse", "hoch", 7))
        v = f.classify("versicherer-example.de", "Hallo", "", "")
        self.assertEqual((v.category, v.level), ("testklasse", "mittel"))
        v = f.classify("example.com", "Schadenmeldung", "", "")
        self.assertEqual((v.category, v.level), ("testklasse", "mittel"))

    def test_body_keyword_alone_is_below_threshold(self):
        v = FinanceFilter(self.rules()).classify("example.com", "Hallo", "", "bitte die Schadenmeldung senden")
        self.assertIsNone(v.category)
        self.assertEqual(v.score, 1)

    def test_penalty_and_exclusion(self):
        f = FinanceFilter(self.rules())
        v = f.classify("example.com", "Werbung: Schadenmeldung", "", "")
        self.assertIsNone(v.category)
        self.assertIn("Werbung", v.reason)
        v = f.classify("news.spam.example", "Police", "", "")
        self.assertIsNone(v.category)

    def test_domain_without_dot_matches_substring(self):
        self.assertEqual(FinanceRuleSet.domain_matches("mein-shop.example", ("shop",)), "shop")
        self.assertIsNone(FinanceRuleSet.domain_matches("notgenerali.de", ("generali.de",)))
        self.assertIsNone(FinanceRuleSet.domain_matches("", ("generali.de",)))

    def test_domain_class_only_for_domains_that_count_alone(self):
        data = dict(CUSTOM, **{"class": [*CUSTOM["class"], {"name": "haendler", "domains": ["laden-example.de"],
                                                          "domain_weight": 2, "keywords": ["Rechnung"]}]})
        rules = self.rules(data)
        self.assertEqual("testklasse", rules.domain_class("versicherer-example.de"))
        self.assertEqual("testklasse", rules.domain_class("Service.Versicherer-Example.de"))   # sub-domain, case
        self.assertIsNone(rules.domain_class("laden-example.de"))       # weight 2 < min_score: needs a keyword
        self.assertIsNone(rules.domain_class("spam.example"))           # excluded
        self.assertIsNone(rules.domain_class("example.com"))
        self.assertIsNone(rules.domain_class(""))

    def test_signals_are_independent_of_class(self):
        v = FinanceFilter(self.rules()).classify("example.com", "Frist läuft", "", "")
        self.assertEqual(v.signals, "frist")

    def test_load_from_toml_file_with_fingerprint(self):
        text = ('min_score = 3\nhigh_score = 6\n[weights]\ndomain = 4\nsubject = 3\nattachment = 2\nbody = 1\n'
                'penalty = -3\n[[class]]\nname = "eigene"\ndomains = ["example.net"]\nkeywords = ["Tarif*"]\n')
        path = self.tmp / "rules.toml"
        path.write_bytes(text.encode("utf-8"))
        rs = FinanceRuleSet.load(path)
        self.assertEqual(rs.fingerprint, hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(FinanceFilter(rs).classify("example.net", "Tarifwechsel", "", "").category, "eigene")

    def test_invalid_rule_files_raise_mail_error(self):
        bad = self.tmp / "bad.toml"
        bad.write_text("min_score = [", encoding="utf-8")
        with self.assertRaises(MailError):
            FinanceRuleSet.load(bad)
        with self.assertRaises(MailError):
            FinanceRuleSet.load(self.tmp / "missing.toml")
        with self.assertRaises(MailError):
            self.rules({**CUSTOM, "class": []})
        with self.assertRaises(MailError):
            self.rules({k: v for k, v in CUSTOM.items() if k != "weights"})
        with self.assertRaises(MailError):
            self.rules({**CUSTOM, "min_score": "3"})


if __name__ == "__main__":
    unittest.main()
