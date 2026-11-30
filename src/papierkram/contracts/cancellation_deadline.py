"""Result of DeadlineCalculator: the next term end Gunnar can still cancel to, and the last day
the cancellation must have arrived."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass


@dataclass(frozen=True)
class CancellationDeadline:
    term_end: dt.date        # last covered day if cancelled in time
    last_day: dt.date        # the cancellation must have arrived by the end of this day
    anytime: bool = False    # open-ended contract: any day, last_day is 'today'

    def text(self) -> str:
        if self.anytime:
            return f"jederzeit, frühestes Ende {self.term_end:%d.%m.%Y}"
        return f"bis {self.last_day:%d.%m.%Y} zum {self.term_end:%d.%m.%Y}"
