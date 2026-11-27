import datetime as dt
import unittest

from analysis.test_position_calculator import YearFactory
from finanzanalyse.analysis.loan_summary import LoanSummary

D = dt.date


class LoanSummaryTest(unittest.TestCase):
    def setUp(self):
        year = YearFactory()
        year.f.instalment(year.f.booking(D(2026, 10, 30), 0, "Bank", "Umbuchung", account=year.loan), 0, 0)
        self.run = year.run({year.loan: {"balance": (D(2026, 10, 30), -12_000_000)}})
        [self.loan] = LoanSummary.for_run(self.run)

    def test_per_year_with_derived_principal(self):
        y2026 = self.loan.year(2026)
        self.assertEqual((y2026.months, y2026.received_cents, y2026.interest_cents, y2026.principal_cents),
                         (10, 1_000_000, 200_000, 800_000))
        self.assertAlmostEqual(y2026.interest_share, 0.2)
        self.assertEqual((self.loan.year(2025).months, self.loan.year(2025).principal_cents), (12, 160_000))

    def test_dict_and_note(self):
        d = self.loan.to_dict()
        self.assertEqual((d["label"], d["balance_cents"], d["balance_date"], d["instalment_cents"]),
                         ("Darlehen Musterbank", -12_000_000, "2026-10-30", 100_000))
        self.assertEqual(d["rows"][-1], {"year": 2026, "months": 10, "interest_cents": 200_000,
                                         "principal_cents": 800_000, "interest_share": 0.2})
        self.assertIn("nur für 1 von 12 Ratengutschriften", d["note"])
        self.assertIn("Unvollständige Jahre (2026)", d["note"])
        self.assertEqual(self.loan.balance_part(), ("Restschuld Darlehen Musterbank am 30.10.2026", "-120.000,00 €"))


if __name__ == "__main__":
    unittest.main()
