import datetime as dt
import unittest

from analysis.series_factory import SeriesFactory
from finanzanalyse.analysis.recurring_detector import RecurringDetector

D = dt.date
START, HORIZON = D(2023, 1, 1), D(2025, 12, 31)


class RecurringPeriodsTest(unittest.TestCase):
    """period fit: date jitter, skipped slots, minimum evidence"""

    def setUp(self):
        self.f = SeriesFactory()

    def detect(self, entries, horizon=HORIZON, start=START):
        return RecurringDetector({1: horizon}, {1: start}).detect(entries)

    def test_month_end_jitter_with_weekends_and_next_first(self):
        bookings = self.f.periodic(D(2023, 1, 31), 36, -1999, offsets=(0, -3, 1, -2, 2, -4, 0, -1))
        series, = self.detect(self.f.entries("name:fitnessclub", bookings))
        self.assertEqual((1, "fixed", 1999, 1999 * 12), (series.interval_months, series.amount_kind,
                                                         series.typical_cents, series.annual_cents))
        self.assertEqual(series.booking_ids, tuple(b.id for b in bookings))
        self.assertEqual(series.skipped, ())
        self.assertTrue(D(2026, 1, 25) <= series.next_expected <= D(2026, 2, 3), series.next_expected)
        self.assertEqual(series.status, "active")

    def test_first_working_day(self):
        bookings = self.f.periodic(D(2024, 1, 1), 24, -4500, offsets=(0, 2, 1, 0, 3, 0, 1, 0))
        series, = self.detect(self.f.entries("name:kita", bookings))
        self.assertEqual(len(series.bookings), 24)
        self.assertEqual(series.skipped, ())

    def test_jitter_at_the_tolerance_edges_does_not_drift(self):
        bookings = self.f.periodic(D(2023, 7, 15), 30, -2500, offsets=(6, -6, 5, -5, 0))
        series, = self.detect(self.f.entries("name:verein", bookings))
        self.assertEqual(series.booking_ids, tuple(b.id for b in bookings))
        self.assertEqual(series.skipped, ())

    def test_quarterly_jitter(self):
        bookings = self.f.periodic(D(2023, 2, 15), 12, -1350, months=3, offsets=(12, -12, 8, -10, 0, 5))
        series, = self.detect(self.f.entries("bank:kontofuehrung", bookings))
        self.assertEqual((3, 12), (series.interval_months, len(series.bookings)))
        self.assertEqual(series.annual_cents, 1350 * 4)

    def test_yearly_jitter(self):
        bookings = self.f.periodic(D(2023, 3, 1), 3, -8900, months=12, offsets=(0, 25, -24))
        series, = self.detect(self.f.entries("name:automobilclub", bookings))
        self.assertEqual((12, 3, 8900), (series.interval_months, len(series.bookings), series.annual_cents))

    def test_skipped_month_stays_in_the_series(self):
        bookings = self.f.periodic(D(2024, 1, 10), 24, -1200, skip=(5,))
        series, = self.detect(self.f.entries("name:zeitung", bookings))
        self.assertEqual(len(series.bookings), 23)
        self.assertEqual(series.skipped, (D(2024, 6, 10),))

    def test_two_purchases_thirty_days_apart_are_no_series(self):
        bookings = [self.f.booking(D(2025, 3, 3), -2345), self.f.booking(D(2025, 4, 2), -1780)]
        self.assertEqual(self.detect(self.f.entries("name:baumarkt", bookings)), [])

    def test_monthly_needs_three_payments(self):
        self.assertEqual(self.detect(self.f.entries("name:app", self.f.periodic(D(2025, 9, 3), 2, -499))), [])
        series, = self.detect(self.f.entries("name:app", self.f.periodic(D(2025, 9, 3), 3, -499)))
        self.assertEqual(series.interval_months, 1)

    def test_few_payments_of_different_amounts_need_a_mandate(self):
        cents = [-1000, -1800, -2600]
        plain = self.f.periodic(D(2025, 6, 10), 3, cents)
        self.assertEqual(self.detect(self.f.entries("name:handwerker", plain)), [])
        with_mandate = self.f.periodic(D(2025, 6, 10), 3, cents, mandate="MANDAT-7")
        series, = self.detect(self.f.entries("name:handwerker", with_mandate))
        self.assertEqual(series.interval_months, 1)

    def test_yearly_two_payments_low_confidence_three_higher(self):
        two, = self.detect(self.f.entries("name:domain", self.f.periodic(D(2024, 5, 20), 2, -1500, months=12)))
        self.assertEqual(two.interval_months, 12)
        self.assertAlmostEqual(two.confidence, 0.5, delta=0.06)
        three, = self.detect(self.f.entries("name:domain", self.f.periodic(D(2023, 5, 20), 3, -1500, months=12)))
        self.assertGreater(three.confidence, two.confidence + 0.15)

    def test_half_yearly_and_bimonthly(self):
        half = self.f.periodic(D(2023, 4, 1), 6, -6000, months=6, offsets=(0, 10, -15))
        bi = self.f.periodic(D(2024, 2, 20), 10, -3300, months=2, offsets=(0, 5, -7))
        result = self.detect(self.f.entries("name:schornsteinfeger", half) + self.f.entries("name:wasser", bi))
        self.assertEqual(sorted((s.interval_months, len(s.bookings)) for s in result), [(2, 10), (6, 6)])


if __name__ == "__main__":
    unittest.main()
