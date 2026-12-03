"""A closed account (account.closed_on) in the analysis: nothing of it is missing after its closing day,
and a series living only on closed accounts ends with them (invented data)."""
import datetime as dt
import unittest

from analysis.series_factory import SeriesFactory
from papierkram.analysis.account_coverage import AccountCoverage
from papierkram.analysis.month_completeness import MonthCompleteness
from papierkram.analysis.position_period import PositionPeriod
from papierkram.analysis.recurring_detector import RecurringDetector
from papierkram.analysis.report_coverage import ReportCoverage

D = dt.date
START = D(2024, 1, 1)


def giro(account_id, start, end, closed_on=None):
    return AccountCoverage(account_id, "giro", f"Girokonto {account_id}", 10, start, end, complete=((start, end),),
                           closed_on=closed_on)


class ClosedCoverageTest(unittest.TestCase):
    def test_months_after_the_closing_count_as_covered(self):
        old = giro(1, START, D(2025, 3, 31), closed_on=D(2025, 3, 31))
        self.assertTrue(PositionPeriod.covers(old, "2025-03"))
        self.assertTrue(PositionPeriod.covers(old, "2025-09"))
        self.assertFalse(PositionPeriod.covers(giro(1, START, D(2025, 3, 31)), "2025-09"), "open: data missing")

    def test_data_ending_before_the_closing_still_misses(self):
        old = giro(1, START, D(2025, 2, 28), closed_on=D(2025, 3, 31))
        self.assertFalse(PositionPeriod.covers(old, "2025-03"))
        self.assertTrue(PositionPeriod.covers(old, "2025-04"))
        self.assertEqual(MonthCompleteness([old]).reason("2025-03"), "Daten nur bis 28.02.2025")

    def test_position_period_is_not_blocked_by_a_closed_giro(self):
        old = giro(1, START, D(2025, 3, 31), closed_on=D(2025, 3, 31))
        new = giro(2, D(2025, 1, 1), D(2026, 10, 31))
        period = PositionPeriod.from_coverage((old, new), D(2026, 10, 31))
        self.assertEqual((period.months[0], period.months[-1], period.reason), ("2025-11", "2026-10", ""))
        completeness = MonthCompleteness([old, new])
        self.assertTrue(completeness.complete("2026-06"))
        self.assertEqual(completeness.reason("2026-10"), "")

    def test_report_names_the_closing(self):
        old = giro(1, START, D(2025, 3, 31), closed_on=D(2025, 3, 31))
        self.assertIn("geschlossen am 31.03.2025", ReportCoverage._account(old)["notes"])


class ClosedSeriesTest(unittest.TestCase):
    def setUp(self):
        self.f = SeriesFactory()

    def detect(self, bookings, horizon, closed=None):
        series, = RecurringDetector({1: horizon}, {1: START}, closed).detect(self.f.entries("name:abo", bookings))
        return series

    def test_series_on_a_closed_account_has_ended(self):
        bookings = self.f.periodic(D(2024, 1, 15), 18, -1000)          # last payment 15.06.2025
        self.assertEqual(self.detect(bookings, D(2025, 6, 30)).status, "active")
        series = self.detect(bookings, D(2025, 6, 30), closed={1: D(2025, 6, 30)})
        self.assertEqual((series.status, series.next_expected), ("ended", None))

    def test_series_also_on_an_open_account_follows_the_open_one(self):
        bookings = self.f.periodic(D(2024, 1, 15), 12, -1000)
        bookings += [self.f.booking(SeriesFactory.add_months(D(2025, 1, 15), i), -1000, account_id=2) for i in range(12)]
        detector = RecurringDetector({1: D(2024, 12, 31), 2: D(2025, 12, 31)}, {1: START, 2: START}, {1: D(2024, 12, 31)})
        series, = detector.detect(self.f.entries("name:abo", bookings))
        self.assertEqual(series.status, "active")


if __name__ == "__main__":
    unittest.main()
