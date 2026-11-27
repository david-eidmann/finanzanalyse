"""bank_transaction.dedup_key: the slot of a booking among those of one account, day and amount,
'v1:<YYYY-MM-DD>:<cents>:<n>'. No text in it (docs/banking.md, "Dedup"); the version prefix
leaves room for another rule, which would need a maintenance command, not a migration.

The slots of a group are always exactly 1..k, handed out in the canonical order of SlotOrder: the
same files in any import order give every booking the same key. A later file that changes the
group may renumber it - inside the database references are by transaction id, the key is the
identity across a rebuild from the raw files only."""
from __future__ import annotations

from typing import Iterable


class DedupKey:
    VERSION = "v1"

    @classmethod
    def make(cls, booking_date: str, amount_cents: int, slot: int) -> str:
        if slot < 1:
            raise ValueError(f"slot {slot}")
        return f"{cls.VERSION}:{booking_date}:{amount_cents}:{slot}"

    @classmethod
    def slot(cls, key: str) -> int:
        parts = key.split(":")
        if len(parts) != 4 or parts[0] != cls.VERSION:
            raise ValueError(f"dedup_key {key!r}: erwartet {cls.VERSION}:<Tag>:<Cent>:<n>")
        return int(parts[3])

    @classmethod
    def check_slots(cls, booking_date: str, amount_cents: int, keys: Iterable[str]) -> None:
        """raises unless the keys of one group are exactly the slots 1..k of that day and amount"""
        keys = sorted(keys)
        expected = sorted(cls.make(booking_date, amount_cents, n) for n in range(1, len(keys) + 1))
        if keys != expected:
            raise RuntimeError(f"dedup_key-Gruppe {booking_date} {amount_cents} Cent: Plätze {keys}, "
                               f"erwartet 1..{len(keys)}")
