"""The canonical order of the bookings of one account, day and amount: slot n of the dedup_key
(docs/banking.md, "Schlüssel"). A function of the group's final state only - the carried content
and the linked file rows - never of the order in which the files arrived.

Sort key, most significant first:
1. text fingerprint of the carried content (BookingText.fingerprint): case, spaces and line
   wraps do not count, so the order survives when the CSV text replaces the PDF text of a booking;
2. the full carried content (empty = None = ''), for bookings of the same text;
3. the linked file rows (file sha256, source line), sorted: two bookings never share a row, so
   bookings with identical content are still told apart, independent of the import order
   whenever the pairing is.
Only bookings without any file row (manual, FinTS) can tie; that is refused, not decided by id."""
from __future__ import annotations

from typing import Iterable, Mapping, Sequence

from ..core.errors import FinanzError
from .booking_text import BookingText
from .parsed_booking import ParsedBooking


class SlotOrder:
    def order(self, bookings: Sequence[Mapping], sources: Mapping[int, Iterable[tuple[str, int]]]) -> list[Mapping]:
        """bookings: rows of one group with id and the content columns; sources: id -> (sha256, line) pairs"""
        keyed = sorted(((self.sort_key(b, sources.get(b["id"], ())), b) for b in bookings), key=lambda kb: kb[0])
        for (left, a), (right, b) in zip(keyed, keyed[1:]):
            if left == right:
                raise FinanzError(
                    f"Buchungen {a['id']} und {b['id']} ({a['booking_date']}, {a['amount_cents']} Cent) sind gleich "
                    "und haben keine Dateizeile, die sie unterscheidet - eine davon ist doppelt erfasst")
        return [b for _, b in keyed]

    @staticmethod
    def sort_key(booking: Mapping, sources: Iterable[tuple[str, int]]) -> tuple:
        content = tuple("" if booking[name] is None else str(booking[name]) for name in ParsedBooking.CONTENT_FIELDS)
        return BookingText.fingerprint(booking), content, tuple(sorted(sources))
