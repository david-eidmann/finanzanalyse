"""Base class of one kind of finding: reads an AnalysisRun (and the Akten), returns Findings.

Periods end at run.horizon (the last day the data reaches), deadlines are judged against run.today.
Own transfers (an own account on the other side, or a category of kind 'transfer') are never the
subject of a finding. The helpers keep the wording of all detectors alike: German, numbers, dates."""
from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Iterable, Sequence

from ..contracts.akte_record import AkteRecord
from ..contracts.deadline_calculator import DeadlineCalculator
from ..core.money import Money
from .analysis_run import AnalysisRun
from .booking import Booking
from .category import Category
from .counterparty import Counterparty
from .finding import Finding
from .recurring_series import RecurringSeries
from .series_continuation import SeriesContinuation


class FindingDetector:
    kind = ""
    ACTIVE = ("active", "new")       # series status that counts as running
    SPENDING_EXCLUDED_ROLES = ("kreditkarte",)   # an aggregate of other spending, not a spending itself

    def __init__(self, run: AnalysisRun, akten: Sequence[AkteRecord] = ()):
        self.run = run
        self.akten = {a.akte_key: a for a in akten}

    def findings(self) -> list[Finding]:
        raise NotImplementedError(f"{type(self).__name__}.findings")

    # --- periods -----------------------------------------------------------------------
    @property
    def horizon(self) -> dt.date:
        return self.run.horizon

    @classmethod
    def months_before(cls, day: dt.date, months: int) -> dt.date:
        index = day.year * 12 + day.month - 1 - months
        year, month = divmod(index, 12)
        return dt.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))

    def window(self, months: int = 12, offset: int = 0) -> tuple[dt.date, dt.date]:
        """(first, last) day of the 'months' months ending 'offset' months before the horizon"""
        end = self.months_before(self.horizon, offset)
        return self.months_before(end, months) + dt.timedelta(days=1), end

    def within(self, booking: Booking, months: int = 12, offset: int = 0) -> bool:
        first, last = self.window(months, offset)
        return first <= booking.booking_date <= last

    def data_since(self) -> dt.date | None:
        """the first day from which every giro account is completely covered (None: no giro)"""
        days = [c.complete_from for c in self.run.coverage if c.kind == "giro"]
        return None if not days or None in days else max(days)

    # --- bookings ------------------------------------------------------------------------
    def category(self, booking: Booking) -> Category:
        return self.run.category(booking)

    def is_own(self, booking: Booking) -> bool:
        return booking.is_own_transfer or self.category(booking).kind == "transfer"

    def spending(self, booking: Booking) -> int:
        """what a booking adds to spending in cents (a refund subtracts): expense categories, and
        unclear bookings by their sign; 0 for own transfers, income and aggregates"""
        if self.is_own(booking):
            return 0
        category = self.category(booking)
        if category.role in self.SPENDING_EXCLUDED_ROLES:
            return 0
        if category.kind == "expense" or (category.is_unclear and booking.is_debit):
            return -booking.amount_cents
        return 0

    def with_role(self, roles: Iterable[str], months: int = 12) -> list[Booking]:
        roles = set(roles)
        return [b for b in self.run.bookings if self.category(b).role in roles and not b.is_own_transfer
                and self.within(b, months)]

    def biggest(self, bookings: Iterable[Booking], top: int = 3) -> str:
        """'A 120,00 € (12x), B 80,00 € (2x)': the largest groups by name, net debit sum"""
        groups: dict[str, list[int]] = {}
        for b in bookings:
            label = self.run.counterparty(b).name or b.booking_text or "ohne Namen"
            entry = groups.setdefault(label, [0, 0])
            entry[0] -= b.amount_cents
            entry[1] += 1
        ordered = sorted(groups.items(), key=lambda item: (-item[1][0], item[0]))[:top]
        return ", ".join(f"{label[:40]} {self.money(cents)} ({n}x)" for label, (cents, n) in ordered)

    @staticmethod
    def newest_first(bookings: Iterable[Booking]) -> tuple[int, ...]:
        return tuple(b.id for b in sorted(bookings, key=lambda b: (b.booking_date, b.id), reverse=True))

    # --- series ------------------------------------------------------------------------
    def series_is_own(self, series: RecurringSeries) -> bool:
        return series.counterparty.basis == "own_account" or self.run.series_category(series).kind == "transfer"

    def running_debit_series(self) -> list[RecurringSeries]:
        """periodic debit series that are running, own transfers excluded"""
        return [s for s in self.run.series if s.is_periodic and s.direction == "debit"
                and s.status in self.ACTIVE and not self.series_is_own(s)]

    @staticmethod
    def series_alt_keys(kind: str, series: RecurringSeries, suffix: str = "") -> tuple[str, ...]:
        """the finding key under every alias of the series' counterparty"""
        rest = series.key[len(series.counterparty.key):]
        return tuple(f"{kind}:{alias}{rest}{suffix}" for alias in sorted(series.counterparty.aliases)
                     if alias != series.counterparty.key)

    @staticmethod
    def counterparty_alt_keys(kind: str, counterparty: Counterparty) -> tuple[str, ...]:
        return tuple(f"{kind}:{alias}" for alias in sorted(counterparty.aliases) if alias != counterparty.key)

    # --- Akten -------------------------------------------------------------------------
    def deadline(self, akte_key: str | None) -> tuple[dt.date, str] | None:
        """the next cancellation deadline of an Akte from today: (last day, German text) or None"""
        found = self.deadlines(akte_key)
        return found[0] if found else None

    def deadlines(self, akte_key: str | None) -> list[tuple[dt.date, str]]:
        """the coming cancellation deadlines of an active Akte, earliest first: the next regular one from
        [laufzeit] and the recorded ones from [[termin]] (sonderkuendigung, frist)"""
        record = self.akten.get(akte_key) if akte_key else None
        if record is None or record.status != "active":
            return []
        today = self.run.today
        found: list[tuple[dt.date, str]] = []
        regular = DeadlineCalculator().next_deadline(record.term, today)
        if regular is not None and not regular.anytime:
            found.append((regular.last_day, f"regulär kündbar {regular.text()}"))
        for note in record.notes:
            if note.is_deadline and note.date >= today:
                label = "Sonderkündigung" if note.kind == "sonderkuendigung" else "Frist"
                found.append((note.date, f"{label} bis {self.date(note.date)}: {note.text}"))
        return sorted(found)

    # --- wording -------------------------------------------------------------------------
    @staticmethod
    def money(cents: int) -> str:
        return Money.format(abs(cents))

    @staticmethod
    def date(day: dt.date) -> str:
        return f"{day:%d.%m.%Y}"

    @staticmethod
    def month(day: dt.date) -> str:
        return f"{day:%m/%Y}"

    @staticmethod
    def pct(value: float) -> str:
        return f"{value:+.0f} %".replace("-", "−")

    @staticmethod
    def name(counterparty: Counterparty, limit: int = 45) -> str:
        return counterparty.name if len(counterparty.name) <= limit else counterparty.name[:limit - 1] + "…"

    def earlier_parts(self, series: RecurringSeries) -> list[RecurringSeries]:
        """earlier series of the same counterparty, direction and interval with a similar amount: the same
        payment before a pause (the detector splits a series at a longer gap)"""
        tolerance = SeriesContinuation.AMOUNT_TOLERANCE * series.typical_cents
        return [t for t in self.run.series if t.counterparty.key == series.counterparty.key and t.key != series.key
                and t.direction == series.direction and t.interval_months == series.interval_months
                and t.last_seen < series.first_seen and abs(t.typical_cents - series.typical_cents) <= tolerance]

    def series_title(self, series: RecurringSeries, since: dt.date | None = None) -> str:
        """'Audible: 9,95 € monatlich seit 08/2022 (119,40 € pro Jahr)'"""
        return (f"{self.name(series.counterparty)}: {self.money(series.typical_cents)} {series.interval_label} "
                f"seit {self.month(since or series.first_seen)} ({self.money(series.annual_cents)} pro Jahr)")

    def series_detail(self, series: RecurringSeries, earlier: Sequence[RecurringSeries] = ()) -> str:
        """'47 Abbuchungen, zuletzt 28.10.2026; Preis seit Beginn unverändert.'"""
        noun = "Abbuchungen" if series.direction == "debit" else "Zahlungseingänge"
        count = len(series.bookings) + sum(len(t.bookings) for t in earlier)
        pauses = f" ({len(earlier)} Pause{'n' if len(earlier) > 1 else ''})" if earlier else ""
        text = f"{count} {noun}{pauses}, zuletzt {self.date(series.last_seen)}; "
        if series.amount_kind == "variable":
            return text + "Betrag schwankt."
        if not series.price_steps:
            return text + "Preis seit Beginn unverändert."
        s = series.price_steps[-1]
        return text + (f"Preis zuletzt geändert am {self.date(s.date)}: {self.money(s.old_cents)} → "
                       f"{self.money(s.new_cents)}.")

    def window_text(self, months: int = 12) -> str:
        first, last = self.window(months)
        return f"{self.date(first)}–{self.date(last)}"
