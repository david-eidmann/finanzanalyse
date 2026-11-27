"""Builds an AnalysisRun from invented bookings for the tests of findings, position, insurance and
report - without a database. Series come from the real RecurringDetector (as in AnalysisService)
unless given explicitly.

    f = RunFactory()                                   # giro account 1, data 2023-01-01 .. 2026-10-31
    f.periodic("Streamfix", dt.date(2024, 1, 5), 22, -999, category="Abo/Streaming")
    f.booking(dt.date(2026, 3, 2), -120000, "Möbelhaus", category="Konsum")
    run = f.build()

Categories are given by path from TAXONOMY (or as a Category); without one a booking is 'Unklar'
(assigned_by 'none'). Counterparty key: 'name:<lower name>' unless given; own transfers 'own:<id>'."""
from __future__ import annotations

import calendar
import datetime as dt
import itertools
from typing import Sequence

from finanzanalyse.analysis.account_coverage import AccountCoverage
from finanzanalyse.analysis.analysis_run import AnalysisRun
from finanzanalyse.analysis.analysis_service import AnalysisService
from finanzanalyse.analysis.assignment import Assignment
from finanzanalyse.analysis.booking import Booking
from finanzanalyse.analysis.category import Category
from finanzanalyse.analysis.counterparty import Counterparty
from finanzanalyse.analysis.loan_instalment import LoanInstalment
from finanzanalyse.analysis.recurring_series import RecurringSeries

C = Category
TAXONOMY = {c.path: c for c in (
    C("Einkommen/Gehalt", "income", "einkommen"),
    C("Kapitalerträge", "income", "kapitalertrag"),
    C("Privat", "expense", "privat"),
    C("Wohnen/Miete", "expense", "wohnen", True),
    C("Darlehen/Rate", "transfer", "darlehen_rate", True),
    C("Darlehen/Zinsen", "expense", "darlehen_zins", True),
    C("Energie/Strom", "expense", "energie", True),
    C("Telekommunikation/Mobilfunk", "expense", "telekom", True),
    C("Versicherung/Kfz", "expense", "versicherung", True, "kfz"),
    C("Versicherung/Haftpflicht", "expense", "versicherung", True, "haftpflicht"),
    C("Versicherung/Hausrat", "expense", "versicherung", True, "hausrat"),
    C("Abos & Mitgliedschaften/Streaming", "expense", "abo", True),
    C("Abos & Mitgliedschaften/Verein", "expense", "abo", True),
    C("Mobilität/Tanken", "expense", "mobilitaet"),
    C("Lebensmittel", "expense", "lebensmittel"),
    C("Konsum", "expense", "konsum"),
    C("Bank/Gebühren", "expense", "bankgebuehr"),
    C("Bank/Sollzinsen", "expense", "sollzins"),
    C("Bargeld", "expense", "bargeld"),
    C("Inkasso & Mahnung", "expense", "inkasso"),
    C("Sparen & Investieren", "transfer", "sparen"),
    C("Umbuchung", "transfer", "umbuchung"),
    C("Geschäftlich?", "expense", "geschaeft"),
    C("Händler unbekannt", "expense", "haendler_unbekannt"),
    C("Unklar", "neutral", "unklar"),
)}
ALIASES = {"Abo/Streaming": "Abos & Mitgliedschaften/Streaming", "Abo/Verein": "Abos & Mitgliedschaften/Verein",
           "Strom": "Energie/Strom", "Mobilfunk": "Telekommunikation/Mobilfunk", "Gehalt": "Einkommen/Gehalt",
           "Miete": "Wohnen/Miete", "Bankgebühr": "Bank/Gebühren", "Sollzins": "Bank/Sollzinsen",
           "Inkasso": "Inkasso & Mahnung", "Sparen": "Sparen & Investieren"}


class RunFactory:
    GIRO = 1
    UNCLEAR = TAXONOMY["Unklar"]

    def __init__(self, start: dt.date = dt.date(2023, 1, 1), horizon: dt.date = dt.date(2026, 10, 31),
                 today: dt.date | None = None):
        self.start, self.horizon = start, horizon
        self.today = today or horizon + dt.timedelta(days=27)
        self._ids = itertools.count(1)
        self._accounts: dict[int, tuple[str, str]] = {self.GIRO: ("giro", "Girokonto Musterbank 1001")}
        self._bookings: list[Booking] = []
        self._counterparties: dict[int, Counterparty] = {}
        self._assignments: dict[int, Assignment] = {}
        self._links: dict[int, str] = {}
        self._instalments: list[LoanInstalment] = []
        self._series: list[RecurringSeries] | None = None

    # --- accounts ----------------------------------------------------------------------
    def account(self, kind: str, label: str | None = None) -> int:
        """a further bank account with the same coverage as the giro"""
        account_id = max(self._accounts) + 1
        self._accounts[account_id] = (kind, label or f"{kind.title()} Musterbank {1000 + account_id}")
        return account_id

    # --- bookings ----------------------------------------------------------------------
    @staticmethod
    def category(path: str) -> Category:
        path = ALIASES.get(path, path)
        try:
            return TAXONOMY[path]
        except KeyError:
            raise KeyError(f"RunFactory: unknown category {path!r} (known: {', '.join(TAXONOMY)})") from None

    def booking(self, day: dt.date, cents: int, name: str = "", category: str | Category | None = None, *,
                account: int = GIRO, purpose: str = "", booking_text: str = "", creditor_id: str | None = None,
                iban: str | None = None, mandate: str | None = None, transfer_to: int | None = None,
                key: str | None = None, aliases: Sequence[str] = (), assigned_by: str | None = None) -> Booking:
        """one booking (cents < 0 = debit) with its counterparty and category"""
        b = Booking(id=next(self._ids), account_id=account, account_kind=self._accounts[account][0],
                    booking_date=day, amount_cents=cents, booking_text=booking_text, purpose=purpose,
                    counterparty_name=name, counterparty_iban=iban, creditor_id=creditor_id,
                    mandate_reference=mandate, transfer_account_id=transfer_to,
                    transfer_account_kind=self._accounts[transfer_to][0] if transfer_to else None)
        self._bookings.append(b)
        self._counterparties[b.id] = self._counterparty(b, key, aliases)
        if category is None:
            self._assignments[b.id] = Assignment(b.id, self.UNCLEAR, assigned_by or "none")
        else:
            cat = category if isinstance(category, Category) else self.category(category)
            self._assignments[b.id] = Assignment(b.id, cat, assigned_by or "rule", "Testregel")
        return b

    def periodic(self, name: str, first: dt.date, count: int, cents: int | Sequence[int],
                 category: str | Category | None = None, months: int = 1, skip: Sequence[int] = (),
                 **fields) -> list[Booking]:
        """count bookings every 'months' from 'first'; cents per booking or one for all; slots in skip left out"""
        result = []
        for i in range(count):
            if i in skip:
                continue
            amount = cents if isinstance(cents, int) else cents[i]
            result.append(self.booking(self.add_months(first, i * months), amount, name, category, **fields))
        return result

    def link(self, bookings: Sequence[Booking], akte_key: str) -> None:
        for b in bookings:
            self._links[b.id] = akte_key

    def instalment(self, booking: Booking, principal_cents: int | None, interest_cents: int | None) -> None:
        """a loan_payment row for a booking on a loan account"""
        self._instalments.append(LoanInstalment(booking.id, booking.account_id, booking.booking_date,
                                                abs(booking.amount_cents), principal_cents, interest_cents))

    def series(self, *series: RecurringSeries) -> None:
        """use exactly these series instead of running the detector"""
        self._series = [*(self._series or []), *series]

    # --- the run -----------------------------------------------------------------------
    def coverage(self) -> tuple[AccountCoverage, ...]:
        result = []
        for account_id, (kind, label) in sorted(self._accounts.items()):
            own = [b.booking_date for b in self._bookings if b.account_id == account_id]
            result.append(AccountCoverage(account_id, kind, label, len(own), min(own, default=None),
                                          max(own, default=None), complete=((self.start, self.horizon),)))
        return tuple(result)

    def build(self) -> AnalysisRun:
        bookings = tuple(sorted(self._bookings, key=lambda b: (b.booking_date, b.id)))
        coverage = self.coverage()
        if self._series is None:
            series = AnalysisService.detect_series(bookings, self._counterparties, coverage)
        else:
            series = tuple(sorted(self._series, key=lambda s: (-s.annual_cents, s.key)))
        return AnalysisRun(today=self.today, bookings=bookings, coverage=coverage,
                           counterparties=dict(self._counterparties), assignments=dict(self._assignments),
                           series=series, akte_links=dict(self._links), loan_instalments=tuple(self._instalments))

    # --- helpers -----------------------------------------------------------------------
    @staticmethod
    def add_months(day: dt.date, months: int) -> dt.date:
        index = day.year * 12 + day.month - 1 + months
        year, month = divmod(index, 12)
        return dt.date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))

    @staticmethod
    def _counterparty(b: Booking, key: str | None, aliases: Sequence[str]) -> Counterparty:
        if b.transfer_account_id is not None and key is None:
            return Counterparty(f"own:{b.transfer_account_id}", f"Eigenes Konto {b.transfer_account_id}",
                                "own_account")
        name = b.counterparty_name or "Bank"
        return Counterparty(key or f"name:{name.lower()}", name, "name", aliases=frozenset(aliases))
