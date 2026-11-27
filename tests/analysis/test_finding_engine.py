"""FindingEngine: ranking by score, decisions applied (also through alias keys), decided ones last."""
import datetime as dt
import unittest

from analysis.run_factory import RunFactory
from finanzanalyse.analysis.finding_engine import FindingEngine

D = dt.date


class FindingEngineTest(unittest.TestCase):
    def setUp(self):
        self.f = RunFactory()
        self.f.periodic("Streamfix", D(2024, 1, 5), 34, -999, "Abo/Streaming", key="cid:DE00ZZZ01",
                        aliases=("name:streamfix",))
        self.f.periodic("Musikbox", D(2024, 1, 9), 34, -1499, "Abo/Streaming")
        self.f.booking(D(2026, 6, 3), -20000, "Automat", "Bargeld")
        self.f.booking(D(2026, 4, 3), -250000, "Herr Muster")

    def findings(self, decisions=None):
        return FindingEngine(self.f.build(), (), decisions).findings()

    def test_ranked_by_score(self):
        found = self.findings()
        scores = [f.score for f in found]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual([f.kind for f in found][:2], ["einmalzahlung", "abo"])
        self.assertEqual(found[-1].kind, "unklar")

    def test_decided_findings_keep_their_decision_and_go_last(self):
        first = self.findings()[0]
        found = self.findings({first.key: ("gewollt", "Geschenk")})
        self.assertEqual(found[-1].key, first.key)
        self.assertEqual(found[-1].decision, "gewollt")
        self.assertTrue(all(f.decision is None for f in found[:-1]))

    def test_decision_under_an_alias_key_matches(self):
        abo = next(f for f in self.findings() if f.counterparty == "Streamfix")
        self.assertTrue(abo.key.startswith("abo:cid:DE00ZZZ01|debit|1|"))
        alias = abo.key.replace("cid:DE00ZZZ01", "name:streamfix")
        self.assertIn(alias, abo.alt_keys)
        decided = next(f for f in self.findings({alias: "erledigt"}) if f.counterparty == "Streamfix")
        self.assertEqual(decided.decision, "erledigt")


if __name__ == "__main__":
    unittest.main()
