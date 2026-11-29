import datetime as dt
import random
import unittest

from analysis.series_factory import SeriesFactory
from finanzanalyse.analysis.recurring_detector import RecurringDetector

D = dt.date
START, HORIZON = D(2023, 1, 1), D(2025, 12, 31)


class RecurringStreamsTest(unittest.TestCase):
    """mixed streams, mandates, irregular habits, keys, order independence"""

    def setUp(self):
        self.f = SeriesFactory()

    def detect(self, entries, horizon=None):
        return RecurringDetector(horizon or {1: HORIZON}, {1: START}).detect(entries)

    def purchases(self, count: int, first: dt.date, days: int, seed: int) -> list:
        rng = random.Random(seed)
        return [self.f.booking(first + dt.timedelta(days=rng.randrange(days)), -rng.randrange(1500, 9000))
                for _ in range(count)]

    def test_subscription_among_purchases(self):
        subscription = self.f.periodic(D(2024, 1, 3), 24, -799)
        near = [self.f.booking(D(2024, 4, 4), -2350), self.f.booking(D(2025, 2, 2), -1999)]
        purchases = self.purchases(5, D(2024, 1, 1), 700, seed=3) + near   # fewer than six a year: one-offs
        series, = self.detect(self.f.entries("name:versandhaus", subscription + purchases))
        self.assertEqual(series.booking_ids, tuple(b.id for b in subscription))
        self.assertEqual(series.amount_kind, "fixed")

    def test_insurer_with_two_contracts(self):
        home = self.f.periodic(D(2023, 3, 1), 3, -31250, months=12)
        liability = self.f.periodic(D(2023, 9, 15), 3, -8990, months=12)
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000001", home + liability))
        self.assertEqual(sorted((s.interval_months, s.typical_cents) for s in result), [(12, 8990), (12, 31250)])
        self.assertEqual(len({s.key for s in result}), 2)

    def test_platform_with_two_subscriptions(self):
        video = self.f.periodic(D(2024, 6, 5), 18, -1299)
        music = self.f.periodic(D(2024, 6, 20), 18, -499)
        result = self.detect(self.f.entries("name:plattform", video + music))
        self.assertEqual(sorted(s.booking_ids for s in result), sorted([tuple(b.id for b in video), tuple(b.id for b in music)]))
        self.assertEqual({s.key for s in result}, {"name:plattform|debit|1|a1299", "name:plattform|debit|1|a499"})

    def test_two_subscriptions_of_the_same_price_get_distinct_keys(self):
        first = self.f.periodic(D(2024, 6, 5), 18, -499)
        second = self.f.periodic(D(2024, 6, 20), 18, -499)
        result = self.detect(self.f.entries("name:plattform", first + second))
        self.assertEqual({s.key for s in result}, {"name:plattform|debit|1|a499-d01", "name:plattform|debit|1|a499-d21"})

    def test_two_subscriptions_on_the_same_day(self):
        video = self.f.periodic(D(2024, 6, 5), 18, -1299)
        music = self.f.periodic(D(2024, 6, 5), 18, -499)
        result = self.detect(self.f.entries("name:plattform", video + music))
        self.assertEqual(sorted(len(s.bookings) for s in result), [18, 18])

    def test_split_by_mandate(self):
        car = self.f.periodic(D(2023, 1, 2), 3, -61000, months=12, mandate="KFZ-1")
        house = self.f.periodic(D(2023, 1, 2), 12, -4100, months=3, mandate="HAUS-2")
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000002", car + house))
        self.assertEqual({s.key for s in result}, {"cid:DE00ZZZ00000000002|debit|12|m:KFZ-1",
                                                   "cid:DE00ZZZ00000000002|debit|3|m:HAUS-2"})

    PREMIUMS = [-30000, -30000, -30000, -36000, -36000]   # two levels: one price step

    def test_old_payments_without_mandate_stay_with_the_only_mandate(self):
        old = self.f.periodic(D(2021, 1, 4), 3, self.PREMIUMS[:3], months=12)
        new = self.f.periodic(D(2024, 1, 4), 2, self.PREMIUMS[3:], months=12, mandate="M1")
        charge = [self.f.booking(D(2024, 6, 10), -2500, mandate="M2")]
        series, = self.detect(self.f.entries("cid:DE00ZZZ00000000003", old + new + charge), {1: D(2025, 6, 30)})
        self.assertEqual(series.booking_ids, tuple(b.id for b in old + new))
        self.assertEqual(series.key, "cid:DE00ZZZ00000000003|debit|12|a30000")   # not split: key as before
        self.assertEqual([(p.old_cents, p.new_cents) for p in series.price_steps], [(30000, 36000)])

    def test_old_payments_without_mandate_join_the_mandate_they_continue(self):
        old = self.f.periodic(D(2021, 1, 4), 3, self.PREMIUMS[:3], months=12)
        new = self.f.periodic(D(2024, 1, 4), 2, self.PREMIUMS[3:], months=12, mandate="M1")
        charges = [self.f.booking(D(2024, 6, 10), -2500, mandate="M2"), self.f.booking(D(2025, 3, 20), -2700, mandate="M2")]
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000003", old + new + charges), {1: D(2025, 6, 30)})
        series, = [s for s in result if s.interval_months == 12]
        self.assertEqual(series.booking_ids, tuple(b.id for b in old + new))
        self.assertEqual(series.key, "cid:DE00ZZZ00000000003|debit|12|m:M1")
        self.assertEqual([(p.old_cents, p.new_cents) for p in series.price_steps], [(30000, 36000)])

    def two_monthly_mandates(self) -> tuple[list, list]:
        old_a = self.f.periodic(D(2023, 3, 5), 12, -1999)
        old_b = self.f.periodic(D(2023, 3, 20), 12, -4999)
        new_a = self.f.periodic(D(2024, 3, 5), 18, -1999, mandate="MA")
        new_b = self.f.periodic(D(2024, 3, 20), 18, -4999, mandate="MB")
        return old_a + new_a, old_b + new_b

    def test_old_payments_without_mandate_join_the_mandate_in_their_phase(self):
        a, b = self.two_monthly_mandates()
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000004", a + b))
        self.assertEqual({s.key: s.booking_ids for s in result},
                         {"cid:DE00ZZZ00000000004|debit|1|m:MA": tuple(x.id for x in a),
                          "cid:DE00ZZZ00000000004|debit|1|m:MB": tuple(x.id for x in b)})

    def test_payment_without_mandate_among_mandates_stays_out(self):
        a, b = self.two_monthly_mandates()
        one_off = self.f.booking(D(2024, 7, 7), -2500)
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000004", a + b + [one_off]))
        self.assertEqual(sorted(len(s.bookings) for s in result), [30, 30])
        self.assertFalse(any(one_off.id in s.booking_ids for s in result))

    def test_premium_with_supplementary_charges_reaches_back_before_the_mandate(self):
        """the old mandate-less premiums join the mandate stream (StreamSplitter), the mandate's own
        supplementary charges do not count against the yearly fit (FitJudge), and a premium that changes
        every year is stepped (AmountLevels)"""
        premiums = [-40000, -44000, -47000, -52000, -61000]
        old = self.f.periodic(D(2022, 1, 4), 3, premiums[:3], months=12)
        new = self.f.periodic(D(2025, 1, 4), 2, premiums[3:], months=12, mandate="M1")
        supplements = [self.f.booking(D(2024, 5, 6), -9000, mandate="M1"), self.f.booking(D(2025, 6, 9), -7000, mandate="M1")]
        other = [self.f.booking(D(2024, 3, 1), -2500, mandate="M2"), self.f.booking(D(2025, 2, 3), -4500, mandate="M2")]
        result = self.detect(self.f.entries("cid:DE00ZZZ00000000005", old + new + supplements + other), {1: D(2026, 6, 30)})
        series, = [s for s in result if s.interval_months == 12]
        self.assertEqual((series.key, series.booking_ids), ("cid:DE00ZZZ00000000005|debit|12|m:M1", tuple(b.id for b in old + new)))
        self.assertEqual(series.amount_kind, "stepped")
        self.assertEqual([(p.old_cents, p.new_cents) for p in series.price_steps],
                         [(40000, 44000), (44000, 47000), (47000, 52000), (52000, 61000)])

    def test_irregular_habit(self):
        purchases = self.purchases(40, D(2025, 1, 1), 365, seed=11)
        series, = self.detect(self.f.entries("name:supermarkt", purchases))
        self.assertEqual((0, None, "variable"), (series.interval_months, series.next_expected, series.amount_kind))
        self.assertEqual(series.key, "name:supermarkt|debit|0|irr")
        self.assertEqual(series.annual_cents, -sum(b.amount_cents for b in purchases))
        self.assertEqual(len(series.bookings), 40)

    def test_few_purchases_stay_out(self):
        self.assertEqual(self.detect(self.f.entries("name:moebelhaus", self.purchases(5, D(2025, 1, 1), 365, seed=5))), [])

    def test_debits_and_credits_are_separate_and_zero_amounts_ignored(self):
        salary = self.f.periodic(D(2024, 1, 28), 24, 312000)
        fee = self.f.periodic(D(2024, 1, 2), 24, -500)
        zero = self.f.periodic(D(2024, 1, 15), 24, 0)
        result = self.detect(self.f.entries("name:arbeitgeber", salary + fee + zero))
        self.assertEqual([(s.direction, len(s.bookings)) for s in result], [("credit", 24), ("debit", 24)])
        self.assertEqual(result[0].annual_cents, 312000 * 12)

    def test_order_of_the_input_does_not_matter(self):
        entries = (self.f.entries("name:plattform", self.f.periodic(D(2024, 6, 5), 18, -1299)
                                  + self.f.periodic(D(2024, 6, 20), 18, -499) + self.purchases(6, D(2024, 6, 1), 500, 2))
                   + self.f.entries("name:supermarkt", self.purchases(30, D(2025, 1, 1), 365, 4)))
        shuffled = list(entries)
        random.Random(1).shuffle(shuffled)
        self.assertEqual(self.detect(entries), self.detect(shuffled))

    def test_key_stays_when_payments_are_added(self):
        bookings = self.f.periodic(D(2024, 1, 31), 24, -1999, offsets=(0, -3, 1, -2, 2))
        early, = self.detect(self.f.entries("name:fitnessclub", bookings[:12]), {1: D(2024, 12, 31)})
        late, = self.detect(self.f.entries("name:fitnessclub", bookings))
        self.assertEqual(early.key, late.key)

    def test_sorted_by_annual_cents(self):
        entries = (self.f.entries("name:a", self.f.periodic(D(2024, 1, 5), 24, -500))
                   + self.f.entries("name:b", self.f.periodic(D(2024, 1, 5), 8, -3000, months=3))
                   + self.f.entries("name:c", self.f.periodic(D(2024, 1, 5), 24, -2000)))
        self.assertEqual([s.annual_cents for s in self.detect(entries)], [24000, 12000, 6000])

    def test_series_on_an_account_without_horizon_is_an_error(self):
        bookings = [self.f.booking(D(2025, m, 5), -500, account_id=9) for m in range(1, 7)]
        with self.assertRaises(ValueError):
            self.detect(self.f.entries("name:x", bookings))


if __name__ == "__main__":
    unittest.main()
