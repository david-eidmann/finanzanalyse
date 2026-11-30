"""Fehlliste source of the analysis (docs/akten.md, 'Fehlliste'): recurring fixed-cost payments without an
Akte, and active Akten whose payees match no booking of the last 14 months. Reads only (links of bookings
without a stored link are matched in memory)."""
from __future__ import annotations

import re

from ..contracts.missing_context import MissingContext
from ..contracts.missing_item import MissingItem
from ..contracts.missing_provider import MissingProvider
from ..core.money import Money
from .analysis_run import AnalysisRun
from .analysis_service import AnalysisService
from .finding_detector import FindingDetector
from .recurring_series import RecurringSeries


class UnlinkedPaymentProvider(MissingProvider):
    name = "Analyse"
    ROLES = ("versicherung", "energie", "telekom", "abo", "darlehen_rate")
    MIN_ANNUAL_CENTS = 5_000
    PRIORITY_MIN, PRIORITY_MAX = 60, 85
    PRIORITY_FULL_CENTS = 100_000        # from this annual cost on: PRIORITY_MAX
    PRIORITY_NO_BOOKINGS = 58
    NO_BOOKING_MONTHS = 14
    AREA_BY_ROLE = {"versicherung": "versicherung", "energie": "haus", "wohnen": "haus", "telekom": "abo",
                    "abo": "abo", "darlehen_rate": "bank", "darlehen_zins": "bank", "mobilitaet": "fahrzeug",
                    "steuern": "steuer"}
    _UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})

    def items(self, context: MissingContext) -> list[MissingItem]:
        run = AnalysisService(context.database, context.today).run(akten=context.akten)
        return self._unlinked(run) + self._without_bookings(run, context)

    def _unlinked(self, run: AnalysisRun) -> list[MissingItem]:
        result = []
        for s in run.series:
            category = run.series_category(s)
            if (not s.is_periodic or s.direction != "debit" or s.status not in ("active", "new")
                    or s.annual_cents < self.MIN_ANNUAL_CENTS or run.series_akte(s) is not None
                    or s.bookings[-1].account_kind == "loan"):      # interest booked by the lender itself
                continue
            if not (category.role in self.ROLES or (category.fixed and category.kind != "transfer")):
                continue
            name = self._name(run, s)
            result.append(MissingItem(
                priority=self._priority(s.annual_cents), akte_key=None,
                what=(f"wiederkehrende Zahlung von {Money.format(s.annual_cents)}/Jahr an {name} "
                      f"ohne Akte ({category.path}, {s.interval_label} seit {s.first_seen:%m/%Y})"),
                why="ohne Akte kennt die Analyse weder Laufzeit noch Kündigungsfrist und sieht Fristen nicht kommen",
                where=(f"papierkram akten new {self._area(category.role)}/{self._slug(name)} anlegen, Unterlagen: "
                       f"papierkram mail search {self._word(name)} --type pdf")))
        return result

    def _without_bookings(self, run: AnalysisRun, context: MissingContext) -> list[MissingItem]:
        since = FindingDetector.months_before(run.horizon, self.NO_BOOKING_MONTHS)
        recent = {akte for b in run.bookings if b.booking_date > since and (akte := run.akte_links.get(b.id))}
        return [MissingItem(
            priority=self.PRIORITY_NO_BOOKINGS, akte_key=r.akte_key,
            what=f"keine Buchung passt zur Akte seit {since:%m/%Y}",
            why="entweder stimmen die Zahlungsempfänger (IBAN, Gläubiger-ID, Namensmuster) nicht oder der Vertrag "
                "läuft nicht mehr – dann status = \"beendet\"",
            where=f"[[zahlungsempfaenger]] in akten/{r.akte_key}/akte.toml mit einer Abbuchung vergleichen "
                  f"(papierkram recurring)")
            for r in context.akten if r.status == "active" and r.payees and r.akte_key not in recent]

    def _priority(self, annual_cents: int) -> int:
        share = min(1.0, (annual_cents - self.MIN_ANNUAL_CENTS) / (self.PRIORITY_FULL_CENTS - self.MIN_ANNUAL_CENTS))
        return round(self.PRIORITY_MIN + share * (self.PRIORITY_MAX - self.PRIORITY_MIN))

    def _area(self, role: str) -> str:
        return self.AREA_BY_ROLE.get(role, "sonstiges")

    @staticmethod
    def _name(run: AnalysisRun, series: RecurringSeries) -> str:
        """the payee; for a transfer to an own account (loan instalment) that account's label"""
        target = series.bookings[-1].transfer_account_id
        if series.counterparty.basis == "own_account" and target is not None:
            try:
                return run.account(target).label
            except KeyError:
                pass
        return series.counterparty.name

    def _slug(self, name: str) -> str:
        words = re.sub(r"[^a-z0-9]+", " ", name.lower().translate(self._UMLAUTS)).split()
        return "_".join(words[:2]) or "vertrag"

    @staticmethod
    def _word(name: str) -> str:
        words = [w for w in re.split(r"\W+", name) if len(w) > 2]
        return words[0] if words else "--finance"
