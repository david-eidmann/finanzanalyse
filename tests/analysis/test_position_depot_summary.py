import unittest

from finanzanalyse.analysis.depot_summary import DepotSummary


class _FakeDepotRepository:
    """the three read methods of DepotRepository with invented rows (dicts stand in for sqlite3.Row)"""
    def __init__(self, positions):
        self._positions = positions

    def depots(self):
        return [{"id": 4}] if self._positions else []

    def latest_snapshots(self, account_id, count=2):
        return [{"id": 9, "exported_at": "2026-11-20T18:00:00"}]

    def positions(self, snapshot_id):
        return [{"name": n, "kind": k, "value_cents": v} for n, k, v in self._positions]


class DepotSummaryTest(unittest.TestCase):
    def test_concentration_and_class_shares(self):
        d = DepotSummary(_FakeDepotRepository([("Welt-ETF Muster", "ETF", 600_000), ("Gold-Zertifikat", "Zertifikat", 100_000),
                                               ("Muster AG", "Aktie", 100_000), ("Schwellen-ETF", "ETF", 200_000)])).to_dict()
        self.assertEqual((d["value_cents"], d["date"], d["largest_name"], d["largest_share"]),
                         (1_000_000, "2026-11-20", "Welt-ETF Muster", 0.6))
        self.assertEqual(d["shares"], [{"label": "ETFs", "share": 0.8}, {"label": "Einzelaktien", "share": 0.1},
                                       {"label": "Sonstige (Zertifikate, Rohstoffe …)", "share": 0.1}])
        self.assertEqual([p["name"] for p in d["positions"]][:2], ["Welt-ETF Muster", "Schwellen-ETF"])
        self.assertIn("'ETF' sagt nichts darüber, wie breit gestreut", d["note"])

    def test_no_depot(self):
        self.assertIsNone(DepotSummary(_FakeDepotRepository([])).to_dict())


if __name__ == "__main__":
    unittest.main()
