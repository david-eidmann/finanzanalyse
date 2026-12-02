"""Compares the reader's reading of a page with the verification reading ('klaeren', same model, other framing)
and names the disagreements the review page must show: a different art, a different separator label (kuerzel),
a different rotation, numbers (digit groups) that occur in one transcript but not in the other (amounts, dates,
reference numbers - the places where a misreading costs most). Which reading is of record: PageVerdict.reading;
the page-level summary for REVIEW/FILE: PageVerdict.doubt. Readings are named 'Lesung' / 'Prüflesung' (both
are the same model)."""
from __future__ import annotations

import re
from collections import Counter

from .page_reading import PageReading

NUMBER = re.compile(r"\d(?:[\d.,/:-]*\d)?")


class ReadingComparison:
    MAX_NUMBERS = 8

    def __init__(self, first: PageReading, second: PageReading):
        self.first = first
        self.second = second

    def flags(self, numbers: bool = True) -> list[str]:
        """numbers=False: without 'Zahlen weichen ab' (a tie-break decides those - PageVerdict.doubt)"""
        a, b = self.first, self.second
        found = []
        if a.art != b.art:
            found.append(f"Art: Lesung '{a.art}', Prüflesung '{b.art}'")
        ka, kb = a.answer.get("kuerzel", ""), b.answer.get("kuerzel", "")
        if (a.art == "trenner" or b.art == "trenner") and ka.strip() != kb.strip():
            found.append(f"Kürzel: Lesung '{ka}', Prüflesung '{kb}'")
        if a.rotation != b.rotation and not ({a.art, b.art} & {"leer", "sichtschutz"}):
            found.append(f"Drehung: Lesung {a.rotation}°, Prüflesung {b.rotation}°")
        only_a, only_b = self.number_difference() if numbers else ([], [])
        if only_a or only_b:
            found.append(f"Zahlen weichen ab: nur Lesung {self._list(only_a)}; nur Prüflesung {self._list(only_b)}")
        return found

    def number_difference(self) -> tuple[list[str], list[str]]:
        """numbers compared by their digits only ('30.11.93' = '30,11,93': measured, both models differ there
        without misreading anything), shown as written"""
        found = []
        for mine, other in ((self.first.text, self.second.text), (self.second.text, self.first.text)):
            theirs = Counter(re.sub(r"\D", "", n) for n in NUMBER.findall(other))
            only = []
            for n in NUMBER.findall(mine):
                key = re.sub(r"\D", "", n)
                if theirs[key] > 0:
                    theirs[key] -= 1
                else:
                    only.append(n)
            found.append(sorted(only))
        return found[0], found[1]

    def _list(self, numbers: list[str]) -> str:
        if not numbers:
            return "-"
        more = len(numbers) - self.MAX_NUMBERS
        return ", ".join(numbers[:self.MAX_NUMBERS]) + (f" (+{more})" if more > 0 else "")
