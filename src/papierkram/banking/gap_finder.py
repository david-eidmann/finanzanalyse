"""Completeness of an account's data: months without bookings, periods no complete file covers,
missing statement numbers."""
from __future__ import annotations

import datetime
from typing import Iterable, Mapping, Sequence


class GapFinder:
    FILTERS = ("debits_only", "credits_only")   # import_file.content_filter of a filtered export

    @staticmethod
    def months_without_bookings(booking_dates: Iterable[str]) -> list[str]:
        """'YYYY-MM' of every month between the first and the last booking that has none"""
        months = {d[:7] for d in booking_dates}
        if not months:
            return []
        year, month = map(int, min(months).split("-"))
        last = max(months)
        missing = []
        while f"{year:04d}-{month:02d}" <= last:
            key = f"{year:04d}-{month:02d}"
            if key not in months:
                missing.append(key)
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return missing

    @classmethod
    def coverage(cls, files: Sequence[Mapping]) -> dict[str, list[tuple[str, str]]]:
        """'complete': merged periods of unfiltered files; 'filtered_only': periods only a filtered
        export covers, 'debits_only' / 'credits_only': the same split by what the export holds;
        'uncovered': holes between complete periods"""
        complete = cls._merge((f["period_start"], f["period_end"]) for f in files
                              if f["content_filter"] == "none" and f["period_start"])
        result = {"complete": complete,
                  "filtered_only": cls._not_complete(files, complete, lambda kind: kind != "none")}
        for name in cls.FILTERS:
            result[name] = cls._not_complete(files, complete, lambda kind, name=name: kind == name)
        result["uncovered"] = [(cls._day(a_end, 1), cls._day(b_start, -1))
                               for (_, a_end), (b_start, _) in zip(complete, complete[1:])]
        return result

    @classmethod
    def _not_complete(cls, files: Sequence[Mapping], complete: list[tuple[str, str]], wanted) -> list[tuple[str, str]]:
        """merged periods of the files with a wanted content_filter, minus the complete periods"""
        spans = cls._merge((f["period_start"], f["period_end"]) for f in files
                           if wanted(f["content_filter"]) and f["period_start"])
        return [piece for span in spans for piece in cls._subtract(span, complete)]

    @staticmethod
    def missing_statements(numbers: Iterable[tuple[int, int]]) -> list[str]:
        """('2020', 7) pairs -> missing ones as '8/2020'; a year may end with statement 12 or 13,
        so a missing 13 is never reported, a missing 12 only if the next year exists"""
        seen = sorted(set(numbers))
        missing = []
        for (y1, n1), (y2, n2) in zip(seen, seen[1:]):
            if y1 == y2:
                missing.extend(f"{n}/{y1}" for n in range(n1 + 1, n2))
            else:
                missing.extend(f"{n}/{y1}" for n in range(n1 + 1, 13))
                for y in range(y1 + 1, y2):
                    missing.append(f"1-12/{y}")
                missing.extend(f"{n}/{y2}" for n in range(1, n2))
        return missing

    # --- date ranges ---------------------------------------------------------------------
    @staticmethod
    def _day(iso: str, delta: int) -> str:
        return (datetime.date.fromisoformat(iso) + datetime.timedelta(days=delta)).isoformat()

    @classmethod
    def _merge(cls, ranges: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
        merged: list[tuple[str, str]] = []
        for start, end in sorted(ranges):
            if merged and start <= cls._day(merged[-1][1], 1):
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        return merged

    @classmethod
    def _subtract(cls, span: tuple[str, str], covered: list[tuple[str, str]]) -> list[tuple[str, str]]:
        pieces = [span]
        for c_start, c_end in covered:
            next_pieces = []
            for start, end in pieces:
                if c_end < start or c_start > end:
                    next_pieces.append((start, end))
                    continue
                if start < c_start:
                    next_pieces.append((start, cls._day(c_start, -1)))
                if end > c_end:
                    next_pieces.append((cls._day(c_end, 1), end))
            pieces = next_pieces
        return pieces
