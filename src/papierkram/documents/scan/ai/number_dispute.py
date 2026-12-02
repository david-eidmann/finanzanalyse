"""One place where the reader's reading ('Lesung') and the verification reading ('Prüflesung') of a page read a
different number: the value as each wrote it (None: that reading has no number there), its character span in
that reading's transcript and the line around it (what the tie-break is shown to find the place on the page).
Built by NumberDisputes; numbered from 1 in transcript order."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class NumberDispute:
    nr: int
    first: str | None                       # the Lesung's value
    second: str | None                      # the Prüflesung's value
    first_span: tuple[int, int] | None = None
    second_span: tuple[int, int] | None = None
    first_line: str = ""
    second_line: str = ""

    @staticmethod
    def digits(value: str | None) -> str:
        return re.sub(r"\D", "", value or "")

    def shown(self) -> str:
        """"Lesung '30.11.199', Prüflesung '30.11.1993'" ('-' where a reading has no number there)"""
        return f"Lesung '{self.first or '-'}', Prüflesung '{self.second or '-'}'"
