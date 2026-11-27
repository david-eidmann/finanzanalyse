"""The dedup rule (docs/banking.md): bookings are matched within one account, day and amount.

A file contributes as many bookings to a (day, amount) group as it has rows there; the database
keeps the maximum any source showed. File rows are paired 1:1 with the existing bookings of the
group: first those with the same text (fingerprint), then the rest by text similarity, then in
order. Rows left over are new bookings. No text goes into the key, so a CSV row and the PDF block
of the same booking, or two exports that format a purpose differently, land on the same booking."""
from __future__ import annotations

import sqlite3

from .booking_match import BookingMatch
from .booking_text import BookingText
from .parsed_booking import ParsedBooking


class BookingMatcher:
    def match(self, existing: list[sqlite3.Row], incoming: list[ParsedBooking]) -> list[BookingMatch]:
        """existing: bookings of one group (ordered by slot); incoming: file rows of that group"""
        free = list(existing)
        open_rows = list(incoming)
        matches: list[BookingMatch] = []
        # 1. same text
        for row in list(open_rows):
            fp = BookingText.fingerprint(row.content())
            hit = next((e for e in free if BookingText.fingerprint(e) == fp), None)
            if hit is not None:
                matches.append(BookingMatch(row, hit, "same_text"))
                free.remove(hit)
                open_rows.remove(row)
        # 2. differing text: most similar pairs first, ties in file / slot order
        if free and open_rows:
            pairs = sorted(((-BookingText.similarity(r.content(), e), i, j)
                            for i, r in enumerate(open_rows) for j, e in enumerate(free)))
            used_rows, used_existing = set(), set()
            for _, i, j in pairs:
                if i in used_rows or j in used_existing:
                    continue
                matches.append(BookingMatch(open_rows[i], free[j], "same_amount"))
                used_rows.add(i)
                used_existing.add(j)
            open_rows = [r for i, r in enumerate(open_rows) if i not in used_rows]
        # 3. the rest is new
        matches.extend(BookingMatch(r, None, "new") for r in open_rows)
        return sorted(matches, key=lambda m: m.incoming.line)
