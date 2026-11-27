"""bank_transaction.dedup_key: the slot of a booking among those of one account, day and amount,
'v1:<YYYY-MM-DD>:<cents>:<n>'. No text in it (docs/banking.md, "Dedup"); the version prefix
leaves room for another rule, which would need a maintenance command, not a migration."""
from __future__ import annotations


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
