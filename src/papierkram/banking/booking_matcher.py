"""The dedup rule (docs/banking.md): bookings are matched within one account, day and amount.

A file contributes as many bookings to a (day, amount) group as it has rows there. Two rows of one
file are never the same booking, and neither are rows of two different statements (statements
partition the bookings: what statement 3 lists, statement 4 does not). So the database keeps, per
group, max(most rows any export showed, sum of the rows of all statements).

File rows are paired 1:1 with the existing bookings of the group that the file may confirm: first
those with the same text (fingerprint), then the rest by text similarity. Rows left over are new
bookings. No text goes into the key, so a CSV row and the PDF block of the same booking, or two
exports that format a purpose differently, land on the same booking.

The text only decides *which* booking of a group a row confirms, never *whether* it confirms one:
on real data two different bookings of one day are often more alike (same shop) than two exports
of the same booking, so a similarity threshold would split real bookings. The count is the rule;
it is exact as long as every file is complete for the days and the side (debit/credit) it covers."""
from __future__ import annotations

import sqlite3
from typing import Collection

from .booking_match import BookingMatch
from .booking_text import BookingText
from .parsed_booking import ParsedBooking


class BookingMatcher:
    def match(self, existing: list[sqlite3.Row], incoming: list[ParsedBooking],
              blocked: Collection[int] = (), preferred: Collection[int] = ()) -> list[BookingMatch]:
        """existing: bookings of one group (ordered by id); incoming: file rows of that group.
        For the rows of a statement: blocked = ids of bookings another statement lists (never
        these), preferred = ids of bookings another file of the same statement lists (these first)"""
        allowed = [e for e in existing if e["id"] not in blocked]
        open_rows = list(incoming)
        matches: list[BookingMatch] = []
        for candidates in ([e for e in allowed if e["id"] in preferred],
                           [e for e in allowed if e["id"] not in preferred]):
            open_rows = self._pair(candidates, open_rows, matches)
        matches.extend(BookingMatch(r, None, "new") for r in open_rows)   # the rest is new
        return sorted(matches, key=lambda m: m.incoming.line)

    @staticmethod
    def _pair(free: list[sqlite3.Row], open_rows: list[ParsedBooking], matches: list[BookingMatch]) -> list[ParsedBooking]:
        """pairs rows with the free bookings 1:1, appends to matches, returns the rows left over"""
        # 1. same text
        for row in list(open_rows):
            fp = BookingText.fingerprint(row.content())
            hit = next((e for e in free if BookingText.fingerprint(e) == fp), None)
            if hit is not None:
                matches.append(BookingMatch(row, hit, "same_text"))
                free.remove(hit)
                open_rows.remove(row)
        # 2. differing text: most similar pairs first, ties in file / id order
        if not (free and open_rows):
            return open_rows
        pairs = sorted(((-BookingText.similarity(r.content(), e), i, j)
                        for i, r in enumerate(open_rows) for j, e in enumerate(free)))
        used_rows, used_existing = set(), set()
        for _, i, j in pairs:
            if i in used_rows or j in used_existing:
                continue
            matches.append(BookingMatch(open_rows[i], free[j], "same_amount"))
            used_rows.add(i)
            used_existing.add(j)
        return [r for i, r in enumerate(open_rows) if i not in used_rows]
