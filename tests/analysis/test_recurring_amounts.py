import datetime as dt
import statistics
import unittest

from analysis.series_factory import SeriesFactory
from finanzanalyse.analysis.recurring_detector import RecurringDetector

D = dt.date
START, HORIZON = D(2023, 1, 1), D(2025, 12, 31)


class RecurringAmountsTest(unittest.TestCase):
    """amount levels: price steps, outliers, variable amounts, double payments"""

    def setUp(self):
        self.f = SeriesFactory()

    def detect(self, entries, start=START):
        return RecurringDetector({1: HORIZON}, {1: start}).detect(entries)

    def test_price_increase_is_a_step(self):
        bookings = self.f.periodic(D(2024, 1, 5), 24, [-999] * 12 + [-1299] * 12)
        series, = self.detect(self.f.entries("name:streamingdienst", bookings))
        self.assertEqual(("stepped", 1299, 1299 * 12), (series.amount_kind, series.typical_cents, series.annual_cents))
        step, = series.price_steps
        self.assertEqual((step.date, step.booking_id, step.old_cents, step.new_cents, step.held_days),
                         (D(2025, 1, 5), bookings[12].id, 999, 1299, 366))

    def test_first_level_of_a_series_beginning_with_the_data_held_unknown_time(self):
        bookings = self.f.periodic(D(2024, 1, 5), 24, [-999] * 12 + [-1299] * 12)
        series, = self.detect(self.f.entries("name:streamingdienst", bookings), start=D(2024, 1, 1))
        self.assertIsNone(series.price_steps[0].held_days)

    def test_price_decrease_and_latest_single_payment_are_steps(self):
        bookings = self.f.periodic(D(2024, 1, 20), 24, [-2000] * 10 + [-1800] * 13 + [-1900])
        series, = self.detect(self.f.entries("name:mobilfunk", bookings))
        self.assertEqual([(s.old_cents, s.new_cents) for s in series.price_steps], [(2000, 1800), (1800, 1900)])
        self.assertEqual(series.typical_cents, 1900)

    def test_single_outlier_is_no_step(self):
        cents = [-2000] * 12
        cents[6] = -3500
        bookings = self.f.periodic(D(2024, 3, 12), 12, cents)
        series, = self.detect(self.f.entries("name:internet", bookings))
        self.assertEqual(("fixed", 2000, ()), (series.amount_kind, series.typical_cents, series.price_steps))
        self.assertIn(bookings[6].id, series.booking_ids)

    def test_variable_bill(self):
        cents = [-4210, -3890, -5120, -4475, -3960, -4730, -5010, -4120, -3720, -4890, -4380, -5180, -4010, -4650]
        bookings = self.f.periodic(D(2024, 11, 8), 14, cents)
        series, = self.detect(self.f.entries("name:telefon", bookings))
        self.assertEqual(("variable", ()), (series.amount_kind, series.price_steps))
        self.assertEqual(series.typical_cents, round(statistics.median(-c for c in cents[-6:])))
        self.assertEqual(series.annual_cents, -sum(cents[-12:]))

    def test_young_variable_series_is_scaled_to_a_year(self):
        cents = [-9000, -11000, -10000, -9500, -10500]
        bookings = self.f.periodic(D(2025, 8, 1), 5, cents)
        series, = self.detect(self.f.entries("name:strom", bookings))
        self.assertEqual(series.amount_kind, "variable")
        self.assertEqual(series.annual_cents, 10000 * 12)

    def test_loan_interest_phase_then_instalment(self):
        interest = [-2096, -2246, -2180, -2246, -2120, -2246, -2201, -2246, -2150, -2246]
        bookings = self.f.periodic(D(2024, 1, 30), 22, interest + [-153259] * 12)
        series, = self.detect(self.f.entries("name:darlehen", bookings))
        self.assertEqual(("stepped", 153259), (series.amount_kind, series.typical_cents))
        step, = series.price_steps
        self.assertEqual((step.new_cents, step.booking_id), (153259, bookings[10].id))

    def test_energy_prepayment_with_steps(self):
        bookings = self.f.periodic(D(2023, 3, 21), 33, [-14000] * 9 + [-17900] * 12 + [-15000] * 12)
        series, = self.detect(self.f.entries("name:stadtwerke", bookings))
        self.assertEqual([(s.old_cents, s.new_cents) for s in series.price_steps], [(14000, 17900), (17900, 15000)])

    def test_double_payment(self):
        bookings = self.f.periodic(D(2024, 1, 5), 24, -1499)
        extra = self.f.booking(D(2024, 5, 19), -1499)
        series, = self.detect(self.f.entries("name:cloudspeicher", bookings + [extra]))
        self.assertEqual(series.double_payments, ((bookings[4].id, extra.id),))
        self.assertIn(extra.id, series.booking_ids)
        self.assertEqual((series.skipped, series.next_expected), ((), D(2026, 1, 5)))

    def test_supplementary_charge_is_no_double_payment(self):
        premiums = self.f.periodic(D(2023, 1, 2), 3, [-48000, -52000, -52000], months=12)
        supplement = self.f.booking(D(2024, 6, 14), -6500)
        series, = self.detect(self.f.entries("name:kfzversicherung", premiums + [supplement]))
        self.assertEqual((series.interval_months, series.double_payments), (12, ()))
        self.assertNotIn(supplement.id, series.booking_ids)
        self.assertEqual([(s.old_cents, s.new_cents) for s in series.price_steps], [(48000, 52000)])

    def test_yearly_two_payments_with_a_strong_step(self):
        premiums = self.f.periodic(D(2024, 1, 2), 2, [-110000, -185000], months=12, mandate="POLICE-1")
        series, = self.detect(self.f.entries("name:kfzversicherung", premiums))
        self.assertEqual((series.amount_kind, series.typical_cents), ("stepped", 185000))

    def test_yearly_premium_changing_every_year_is_stepped(self):
        premiums = self.f.periodic(D(2022, 1, 3), 4, [-40000, -44000, -47000, -52000], months=12)
        series, = self.detect(self.f.entries("name:kfzversicherung", premiums))
        self.assertEqual(series.amount_kind, "stepped")
        self.assertEqual([(s.old_cents, s.new_cents) for s in series.price_steps],
                         [(40000, 44000), (44000, 47000), (47000, 52000)])

    def test_yearly_purchases_of_wandering_amounts_are_no_series(self):
        purchases = self.f.periodic(D(2022, 11, 20), 4, [-6500, -12300, -1300, -2000], months=12)
        self.assertEqual(self.detect(self.f.entries("name:elektronikmarkt", purchases)), [])


if __name__ == "__main__":
    unittest.main()
