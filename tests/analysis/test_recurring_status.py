import datetime as dt
import unittest

from analysis.series_factory import SeriesFactory
from finanzanalyse.analysis.recurring_detector import RecurringDetector

D = dt.date
START = D(2023, 1, 1)


class RecurringStatusTest(unittest.TestCase):
    """status and next expected payment against the horizon of the account"""

    def setUp(self):
        self.f = SeriesFactory()

    def status(self, bookings, horizon, start=START):
        series, = RecurringDetector({1: horizon}, {1: start}).detect(self.f.entries("name:abo", bookings))
        return series

    def test_active_with_next_expected(self):
        series = self.status(self.f.periodic(D(2024, 1, 15), 24, -1000), D(2025, 12, 31))
        self.assertEqual((series.status, series.next_expected), ("active", D(2026, 1, 15)))

    def test_overdue(self):
        series = self.status(self.f.periodic(D(2024, 1, 5), 23, -1000), D(2025, 12, 20))
        self.assertEqual((series.status, series.next_expected), ("overdue", D(2025, 12, 5)))

    def test_ended_after_one_full_interval(self):
        series = self.status(self.f.periodic(D(2024, 1, 5), 21, -1000), D(2025, 12, 20))
        self.assertEqual((series.status, series.next_expected), ("ended", None))

    def test_yearly_ends_sixty_days_after_the_missing_payment(self):
        bookings = self.f.periodic(D(2023, 3, 1), 2, -5000, months=12)
        self.assertEqual(self.status(bookings, D(2025, 4, 15)).status, "overdue")
        self.assertEqual(self.status(bookings, D(2025, 5, 15)).status, "ended")

    def test_new_series(self):
        series = self.status(self.f.periodic(D(2025, 10, 5), 3, -1500), D(2025, 12, 20))
        self.assertEqual(series.status, "new")

    def test_series_beginning_with_the_data_is_not_new(self):
        series = self.status(self.f.periodic(D(2025, 10, 5), 3, -1500), D(2025, 12, 20), start=D(2025, 10, 1))
        self.assertEqual(series.status, "active")

    def test_horizon_is_the_latest_of_the_series_accounts(self):
        bookings = self.f.periodic(D(2024, 1, 15), 12, -1000)
        bookings += [self.f.booking(SeriesFactory.add_months(D(2025, 1, 15), i), -1000, account_id=2) for i in range(12)]
        detector = RecurringDetector({1: D(2024, 12, 31), 2: D(2025, 12, 31)}, {1: START, 2: START})
        series, = detector.detect(self.f.entries("name:abo", bookings))
        self.assertEqual((series.status, len(series.bookings)), ("active", 24))


if __name__ == "__main__":
    unittest.main()
