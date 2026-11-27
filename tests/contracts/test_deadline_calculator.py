import datetime as dt
import unittest

from finanzanalyse.contracts.contract_term import ContractTerm
from finanzanalyse.contracts.deadline_calculator import DeadlineCalculator
from finanzanalyse.contracts.period import Period

D = dt.date


def yearly(first_end, notice="1 Monat", start=None):
    return ContractTerm(start=start, first_term_end=first_end, renewal_kind=ContractTerm.RENEWS,
                        renewal=Period.parse("12 Monate"), notice=Period.parse(notice))


class PeriodTest(unittest.TestCase):
    def test_parse_units(self):
        self.assertEqual(Period.parse("1 Monat"), Period(months=1))
        self.assertEqual(Period.parse("3 Monate"), Period(months=3))
        self.assertEqual(Period.parse("2 Jahre"), Period(months=24))
        self.assertEqual(Period.parse("6 Wochen"), Period(days=42))
        self.assertEqual(Period.parse(" 14 tage "), Period(days=14))
        for bad in ("", "Monat", "1,5 Monate", "3 Quartale"):
            with self.assertRaises(ValueError, msg=bad):
                Period.parse(bad)

    def test_month_arithmetic_clamps(self):
        self.assertEqual(Period(months=1).before(D(2027, 3, 31)), D(2027, 2, 28))
        self.assertEqual(Period(months=1).after(D(2024, 1, 31)), D(2024, 2, 29))
        self.assertEqual(Period(months=12).text(), "1 Jahr")
        self.assertEqual(Period(days=42).text(), "6 Wochen")


class DeadlineCalculatorTest(unittest.TestCase):
    def setUp(self):
        self.calc = DeadlineCalculator()

    def test_yearly_contract_one_month_to_year_end(self):
        term = yearly(D(2021, 12, 31), start=D(2021, 2, 10))
        d = self.calc.next_deadline(term, D(2026, 11, 27))
        self.assertEqual((d.term_end, d.last_day), (D(2026, 12, 31), D(2026, 11, 30)))
        # the last day itself still counts, the day after moves to the next year
        self.assertEqual(self.calc.next_deadline(term, D(2026, 11, 30)).term_end, D(2026, 12, 31))
        d = self.calc.next_deadline(term, D(2026, 12, 1))
        self.assertEqual((d.term_end, d.last_day), (D(2027, 12, 31), D(2027, 11, 30)))

    def test_three_months_notice(self):
        d = self.calc.next_deadline(yearly(D(2025, 12, 31), "3 Monate"), D(2026, 1, 15))
        self.assertEqual((d.term_end, d.last_day), (D(2026, 12, 31), D(2026, 9, 30)))

    def test_mid_year_term_and_weeks(self):
        term = yearly(D(2024, 3, 31), "6 Wochen")
        d = self.calc.next_deadline(term, D(2026, 2, 1))
        self.assertEqual((d.term_end, d.last_day), (D(2026, 3, 31), D(2026, 2, 17)))

    def test_first_term_still_ahead(self):
        term = ContractTerm(first_term_end=D(2027, 6, 30), renewal_kind=ContractTerm.RENEWS,
                            renewal=Period(months=12), notice=Period(months=3))
        d = self.calc.next_deadline(term, D(2026, 11, 27))
        self.assertEqual((d.term_end, d.last_day), (D(2027, 6, 30), D(2027, 3, 31)))

    def test_open_ended_after_first_term(self):
        term = ContractTerm(first_term_end=D(2025, 5, 31), renewal_kind=ContractTerm.OPEN_ENDED,
                            notice=Period(months=1))
        d = self.calc.next_deadline(term, D(2026, 11, 27))
        self.assertTrue(d.anytime)
        self.assertEqual((d.last_day, d.term_end), (D(2026, 11, 27), D(2026, 12, 27)))

    def test_fixed_term_and_unknown(self):
        fixed = ContractTerm(first_term_end=D(2026, 12, 31), renewal_kind=ContractTerm.FIXED, notice=Period(months=1))
        self.assertEqual(self.calc.next_deadline(fixed, D(2026, 11, 1)).last_day, D(2026, 11, 30))
        self.assertIsNone(self.calc.next_deadline(fixed, D(2026, 12, 1)))
        self.assertIsNone(self.calc.next_deadline(ContractTerm(first_term_end=D(2026, 12, 31)), D(2026, 1, 1)))
        self.assertIsNone(self.calc.next_deadline(ContractTerm(notice=Period(months=1)), D(2026, 1, 1)))

    def test_month_end_terms_do_not_drift(self):
        term = ContractTerm(first_term_end=D(2024, 2, 29), renewal_kind=ContractTerm.RENEWS,
                            renewal=Period(months=1), notice=Period(days=0))
        ends = self.calc.term_ends(term, D(2024, 6, 30))
        self.assertEqual(ends, [D(2024, 2, 29), D(2024, 3, 31), D(2024, 4, 30), D(2024, 5, 31), D(2024, 6, 30)])

    def test_term_rejects_inconsistent_renewal(self):
        with self.assertRaises(ValueError):
            ContractTerm(renewal_kind=ContractTerm.RENEWS)
        with self.assertRaises(ValueError):
            ContractTerm(renewal_kind=ContractTerm.RENEWS, renewal=Period(days=14))


if __name__ == "__main__":
    unittest.main()
