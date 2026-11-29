import datetime as dt
import unittest

from analysis.category_report_case import CategoryReportCase
from finanzanalyse.analysis.analysis_error import AnalysisError
from finanzanalyse.analysis.category_report_builder import CategoryReportBuilder


class CategoryReportBuilderTest(unittest.TestCase):
    def setUp(self):
        self.data = CategoryReportBuilder(CategoryReportCase.run(), CategoryReportCase.choice(),
                                          dt.datetime(2026, 11, 1, 12, 0)).build()
        self.months = {m["month"]: m for m in self.data["months"]}

    def test_every_month_of_the_range_also_without_spending(self):
        months = [m["month"] for m in self.data["months"]]
        self.assertEqual(months[0], "2023-01")
        self.assertEqual(months[-1], "2026-10")
        self.assertEqual(len(months), 46)
        self.assertEqual(self.months["2024-08"]["total_cents"], 0)

    def test_first_and_current_month_incomplete(self):
        incomplete = [m["month"] for m in self.data["months"] if not m["complete"]]
        self.assertEqual(incomplete, ["2023-01", "2026-10"])
        self.assertIn("15.01.2023", self.months["2023-01"]["reason"])
        self.assertIn("20.10.2026", self.months["2026-10"]["reason"])

    def test_parts_in_taxonomy_order_and_add_up(self):
        self.assertEqual(self.data["category"]["parts"], ["Supermarkt", "Bäcker", "Lebensmittel (ohne Unterkategorie)"])
        for m in self.data["months"]:
            self.assertEqual(sum(m["parts"].values()), m["total_cents"], m["month"])
        self.assertEqual(self.months["2024-05"]["parts"]["Supermarkt"], 10000 - 3000)   # refund deducted
        self.assertEqual(self.months["2025-07"]["parts"]["Lebensmittel (ohne Unterkategorie)"], 500)

    def test_years_sum_the_months_and_average_only_complete_months(self):
        y2023 = next(y for y in self.data["years"] if y["year"] == "2023")
        months_2023 = [m for m in self.data["months"] if m["month"].startswith("2023")]
        self.assertEqual(y2023["total_cents"], sum(m["total_cents"] for m in months_2023))
        self.assertEqual((y2023["months"], y2023["complete_months"]), (12, 11))
        complete = [m["total_cents"] for m in months_2023 if m["complete"]]
        self.assertEqual(y2023["average_cents"], round(sum(complete) / 11))
        self.assertIsNone(y2023["change_share"])
        y2024 = next(y for y in self.data["years"] if y["year"] == "2024")
        self.assertAlmostEqual(y2024["change_share"], y2024["average_cents"] / y2023["average_cents"] - 1, places=3)
        self.assertEqual(sum(y["total_cents"] for y in self.data["years"]), self.data["summary"]["total_cents"])

    def test_last_12_complete_months_against_the_12_before(self):
        c = self.data["comparison"]
        self.assertEqual((c["recent"]["from"], c["recent"]["to"]), ("2025-10", "2026-09"))
        self.assertEqual((c["before"]["from"], c["before"]["to"]), ("2024-10", "2025-09"))
        self.assertTrue(c["comparable"])
        total = c["rows"][-1]
        self.assertIsNone(total["part"])
        self.assertEqual(total["recent_cents"], sum(self.months[m]["total_cents"] for m in self.months
                                                    if "2025-10" <= m <= "2026-09"))
        self.assertEqual(total["change_cents"], total["recent_cents"] - total["before_cents"])

    def test_summary_names_refunds(self):
        s = self.data["summary"]
        self.assertEqual((s["refunds"], s["refund_cents"]), (1, 3000))
        self.assertEqual(s["total_cents"], s["debit_cents"] - s["refund_cents"])

    def test_counterparties_and_largest(self):
        top = self.data["counterparties"]["all"]["items"][0]
        self.assertEqual(top["name"], "Frischmarkt Muster")
        self.assertEqual(top["refunds"], 1)
        self.assertEqual(top["payments"], 45)
        self.assertEqual(top["average_cents"], round((44 * 10000 + 7000) / 45))
        self.assertEqual(self.data["counterparties"]["all"]["total_cents"], self.data["summary"]["total_cents"])
        self.assertEqual(self.data["largest"][0]["amount_cents"], 45000)
        self.assertEqual(self.data["largest"][0]["counterparty"], "Hofgut Erfunden")

    def test_outside_pots_same_periods(self):
        out = self.data["outside"]
        self.assertEqual(out["periods"][0], "Gesamt")
        self.assertEqual(out["periods"][-1], "letzte 12 Monate")
        rows = {r["label"]: r for r in out["rows"]}
        self.assertEqual(rows["Bargeld"]["values"]["2025"], 5000)
        self.assertEqual(rows["Händler unbekannt"]["values"]["Gesamt"], 1234)
        self.assertEqual(rows["Unklar"]["values"]["2025"], 999)                 # credits left out
        self.assertIn("Konsum/Onlinehandel", rows["Onlinehandel"]["missing"])
        self.assertEqual(out["category"]["Gesamt"], self.data["summary"]["total_cents"])

    def test_pot_of_the_chosen_category_itself_is_left_out(self):
        data = CategoryReportBuilder(CategoryReportCase.run(), CategoryReportCase.choice("bargeld")).build()
        self.assertNotIn("Bargeld", [r["label"] for r in data["outside"]["rows"]])
        self.assertEqual(data["summary"]["total_cents"], 5000)

    def test_choice(self):
        self.assertEqual(CategoryReportCase.choice("händler UNBEKANNT").slug, "haendler_unbekannt")
        with self.assertRaises(AnalysisError) as e:
            CategoryReportCase.choice("Lebensmittel/Supermarkt")
        self.assertIn("Lebensmittel", str(e.exception))
        self.assertIn("Bargeld", str(e.exception))
