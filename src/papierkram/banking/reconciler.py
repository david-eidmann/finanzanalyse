"""Balance reconciliation: between two known balances the bookings must add up to the change.
A balance is the end-of-day balance of its date; bookings count by booking day."""
from __future__ import annotations

import bisect
from typing import Mapping, Sequence

from .reconciliation import Reconciliation
from .reconciliation_step import ReconciliationStep


class Reconciler:
    def reconcile(self, balances: Sequence[Mapping], daily: Sequence[Mapping]) -> Reconciliation:
        """balances: rows with balance_date, balance_cents (sorted by date); daily: booking_date, total, n"""
        result = Reconciliation(checkpoints=len(balances), total_bookings=sum(d["n"] for d in daily))
        by_day: dict[str, list[int]] = {}
        for b in balances:
            by_day.setdefault(b["balance_date"], []).append(b["balance_cents"])
        for day, values in by_day.items():
            if len(set(values)) > 1:
                result.conflicts.append({"date": day, "balances": sorted(set(values))})
        days = sorted(by_day)
        dates = [d["booking_date"] for d in daily]
        prefix_sum, prefix_n = [0], [0]
        for d in daily:
            prefix_sum.append(prefix_sum[-1] + d["total"])
            prefix_n.append(prefix_n[-1] + d["n"])

        def upto(day: str) -> tuple[int, int]:   # sum and count of bookings with booking_date <= day
            i = bisect.bisect_right(dates, day)
            return prefix_sum[i], prefix_n[i]

        for a, b in zip(days, days[1:]):
            (sa, na), (sb, nb) = upto(a), upto(b)
            result.steps.append(ReconciliationStep(a, b, by_day[a][0], by_day[b][0], sb - sa, nb - na))
        if days and dates:
            first_sum, first_n = upto(days[0])
            if first_n:
                result.opening_date = dates[0]
                result.opening_balance = by_day[days[0]][0] - first_sum
                result.unchecked_until = days[0]
                result.unchecked_before = first_n
            last_sum, last_n = upto(days[-1])
            if prefix_n[-1] > last_n:
                result.unchecked_bookings = prefix_n[-1] - last_n
                result.unchecked_after = days[-1]
        return result
