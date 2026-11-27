import datetime as dt
import json
import unittest

from analysis.report_fixture import ReportFixture
from analysis.test_position_calculator import YearFactory
from finanzanalyse.analysis.categorize_result import CategorizeResult
from finanzanalyse.analysis.finding import Finding
from finanzanalyse.analysis.html_report import HtmlReport
from finanzanalyse.analysis.report_builder import ReportBuilder

D = dt.date


def shape(value):
    """the key structure of a report dict: dicts by key, lists by the merged shape of their items,
    leaves as 'leaf' (whatever the type, None included)"""
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    if isinstance(value, list):
        merged = None
        for item in value:
            merged = merge(merged, shape(item))
        return [] if merged is None else [merged]
    return "leaf"


def merge(a, b):
    if a is None or a == []:
        return b
    if b is None or b == []:
        return a
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: merge(a.get(k), b.get(k)) for k in a.keys() | b.keys()}
    if isinstance(a, list) and isinstance(b, list):
        return [merge(a[0], b[0])]
    if "leaf" in (a, b) and (isinstance(a, (dict, list)) or isinstance(b, (dict, list))):
        return a if a != "leaf" else b       # None (a leaf) where the other item has a dict, e.g. loan
    return a


class ReportBuilderTest(unittest.TestCase):
    def setUp(self):
        year = YearFactory()
        f = year.f
        f.periodic("Musterversicherung", D(2023, 1, 2), 4, -40000, "Versicherung/Kfz", months=12)
        f.periodic("Streamfix", D(2024, 1, 5), 34, [-799] * 12 + [-999] * 22, "Abo/Streaming")
        run = year.run({f.GIRO: {"balance": (D(2026, 10, 31), 500_000)},
                        year.clearing: {"uncovered": ((D(2024, 1, 1), D(2024, 1, 31)),)}})
        findings = [Finding("abo:name:streamfix", "abo", "Streaming-Abo", "Monatlich 9,99 €.", 11988, 0.8,
                            "Nutzt du Streamfix noch?", tuple(b.id for b in reversed(run.bookings) if
                                                             b.counterparty_name == "Streamfix"),
                            "Streamfix"),
                    Finding("bargeld:x", "bargeld", "Bargeld", "x", 5000, 0.2, "?", (), decision="gewollt")]
        depot = {"value_cents": 1_000_000, "date": "2026-10-30", "largest_name": "Welt-ETF Muster",
                 "largest_share": 0.6, "shares": [{"label": "ETFs", "share": 1.0}],
                 "positions": [{"name": "Welt-ETF Muster", "kind": "ETF", "value_cents": 600_000, "share": 0.6}],
                 "note": "Kurswerte aus der Depotübersicht."}
        categorized = CategorizeResult(len(run.bookings), {}, 0, 2, 8000, 9_000_000)
        self.data = ReportBuilder(run, findings, categorized, (), depot,
                                  dt.datetime(2026, 11, 27, 10, 15)).build()

    def test_same_key_structure_as_the_fixture(self):
        self.assertEqual(shape(ReportFixture.full()), shape(self.data))

    def test_json_and_html(self):
        json.loads(json.dumps(self.data))
        html = HtmlReport().render(self.data)
        for heading in ("Auffälligkeiten", "Wiederkehrende Zahlungen", "Versicherungen", "Finanzlage",
                        "Datenabdeckung"):
            self.assertIn(f"<h2>{heading}</h2>", html)
        self.assertIn("finanz findings abo:name:streamfix", html)
        self.assertIn("Sparquote", html)

    def test_summary_and_parts(self):
        s = self.data["summary"]
        self.assertEqual((s["findings"], s["annual_effect_cents"]), (2, 11988))
        self.assertEqual(self.data["findings"][0]["evidence_total"], 34)
        self.assertEqual(len(self.data["findings"][0]["evidence"]), 8)
        self.assertEqual(self.data["findings"][0]["evidence"][0]["account"], "Girokonto Musterbank 1001")
        self.assertIn("Streamfix", [r["counterparty"] for r in self.data["recurring"]])
        self.assertEqual(self.data["insurance"]["contracts"][0]["name"], "Musterversicherung")
        self.assertEqual(self.data["position"]["loan"]["label"], "Darlehen Musterbank")
        self.assertEqual(self.data["coverage"]["categorized"]["unclear"], 2)
        self.assertEqual(self.data["generated_at"], "2026-11-27T10:15:00")


if __name__ == "__main__":
    unittest.main()
