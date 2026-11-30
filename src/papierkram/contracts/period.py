"""A length of time as written in contracts: '1 Monat', '3 Monate', '6 Wochen', '14 Tage', '1 Jahr'.
Months and years are kept as months (calendar arithmetic), days and weeks as days."""
from __future__ import annotations

import calendar
import datetime as dt
import re
from dataclasses import dataclass

_UNITS = {
    "tag": ("days", 1), "tage": ("days", 1),
    "woche": ("days", 7), "wochen": ("days", 7),
    "monat": ("months", 1), "monate": ("months", 1),
    "jahr": ("months", 12), "jahre": ("months", 12),
}
_PATTERN = re.compile(r"^\s*(\d+)\s*([A-Za-zäÄ]+)\s*$")


@dataclass(frozen=True)
class Period:
    months: int = 0
    days: int = 0

    @classmethod
    def parse(cls, text: str) -> "Period":
        """'3 Monate' -> Period(months=3); raises ValueError with a German reason"""
        m = _PATTERN.match(text or "")
        unit = _UNITS.get(m.group(2).lower()) if m else None
        if unit is None:
            raise ValueError(f"{text!r} ist keine Dauer (z. B. '1 Monat', '3 Monate', '6 Wochen', '14 Tage', '1 Jahr')")
        count = int(m.group(1)) * unit[1]
        return cls(months=count) if unit[0] == "months" else cls(days=count)

    @property
    def is_months(self) -> bool:
        return self.days == 0

    def before(self, day: dt.date) -> dt.date:
        """the date this period before 'day' (month arithmetic clamps to the month's last day)"""
        return self._shift(day, -1)

    def after(self, day: dt.date) -> dt.date:
        return self._shift(day, 1)

    def _shift(self, day: dt.date, sign: int) -> dt.date:
        if self.days:
            return day + dt.timedelta(days=sign * self.days)
        total = day.year * 12 + (day.month - 1) + sign * self.months
        year, month = divmod(total, 12)
        month += 1
        return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))

    def text(self) -> str:
        if self.days:
            if self.days % 7 == 0:
                n = self.days // 7
                return f"{n} Woche" if n == 1 else f"{n} Wochen"
            return f"{self.days} Tag" if self.days == 1 else f"{self.days} Tage"
        if self.months and self.months % 12 == 0:
            n = self.months // 12
            return f"{n} Jahr" if n == 1 else f"{n} Jahre"
        return f"{self.months} Monat" if self.months == 1 else f"{self.months} Monate"
