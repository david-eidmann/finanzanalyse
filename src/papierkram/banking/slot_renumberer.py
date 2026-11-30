"""Gives the bookings of one account, day and amount the slots 1..k of their canonical order
(SlotOrder) - after an import merged rows into the group or a booking left or joined it by
'papierkram booking merge'. Bookings whose slot moves get a new key; references are by id."""
from __future__ import annotations

from .dedup_key import DedupKey
from .repository import BankingRepository
from .slot_order import SlotOrder


class SlotRenumberer:
    def __init__(self, repo: BankingRepository):
        self.repo = repo

    def renumber(self, account_id: int, day: str, amount: int) -> None:
        group = self.repo.group(account_id, day, amount)
        current = {b["id"]: b["dedup_key"] for b in group}
        ordered = SlotOrder().order(group, self.repo.group_sources(account_id, day, amount))
        wanted = {b["id"]: DedupKey.make(day, amount, n) for n, b in enumerate(ordered, start=1)}
        self.repo.set_dedup_keys({i: key for i, key in wanted.items() if key != current[i]})
