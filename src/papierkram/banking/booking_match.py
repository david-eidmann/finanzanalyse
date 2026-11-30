"""How one file row relates to the bookings already in the database."""
from __future__ import annotations

import dataclasses
import sqlite3

from .parsed_booking import ParsedBooking


@dataclasses.dataclass(frozen=True)
class BookingMatch:
    incoming: ParsedBooking
    existing: sqlite3.Row | None   # None = a new booking
    kind: str                      # transaction_source.match_kind: new, same_text, same_amount
