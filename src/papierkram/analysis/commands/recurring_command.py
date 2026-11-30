"""papierkram recurring [--json] [--all] [--key SCHLÜSSEL|NR]

The recurring payments the detector finds: running ones (--all adds the ended ones) as a table, debits
first; with --key the bookings, price steps and gaps of one series."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..analysis_error import AnalysisError
from ..analysis_run import AnalysisRun
from ..german_format import GermanFormat
from ..recurring_series import RecurringSeries
from .refreshed_run import RefreshedRun

G = GermanFormat


class RecurringCommand(Command):
    NAME_WIDTH = 32
    CATEGORY_WIDTH = 28
    PURPOSE_WIDTH = 60

    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="maschinenlesbar ausgeben")
        parser.add_argument("--all", action="store_true", help="auch beendete Serien zeigen")
        parser.add_argument("--key", metavar="SCHLÜSSEL", help="eine Serie mit allen Buchungen (Schlüssel oder Nummer)")

    def run(self, args, ctx) -> int:
        run = RefreshedRun(ctx, quiet=args.json).run
        series = self._ordered(run)
        shown = [(n, s) for n, s in enumerate(series, 1) if args.all or s.status != "ended"]
        out = ctx.output
        if args.key:
            n, s = self._find(series, args.key)
            if args.json:
                data = self._dict(run, s, n)
                data["bookings"] = [{"id": b.id, "date": b.booking_date.isoformat(), "amount_cents": b.amount_cents,
                                     "purpose": " ".join(b.purpose.split())} for b in s.bookings]
                out.line(json.dumps(data, ensure_ascii=False, indent=1))
            else:
                self._detail(run, s, out)
            return 0
        if args.json:
            out.line(json.dumps([self._dict(run, s, n) for n, s in shown], ensure_ascii=False, indent=1))
            return 0
        self._table(run, shown, out)
        return 0

    # --- selection -----------------------------------------------------------------------
    @staticmethod
    def _ordered(run: AnalysisRun) -> list[RecurringSeries]:
        """every series in display order; its position is the number Gunnar can use with --key"""
        return sorted(run.series, key=lambda s: (s.direction != "debit", s.status == "ended", not s.is_periodic,
                                             -s.annual_cents, s.key))

    @staticmethod
    def _find(series: list[RecurringSeries], key: str) -> tuple[int, RecurringSeries]:
        key = key.strip()
        for n, s in enumerate(series, 1):
            if s.key == key:
                return n, s
        if key.isdigit() and 1 <= int(key) <= len(series):
            return int(key), series[int(key) - 1]
        hits = [(n, s) for n, s in enumerate(series, 1) if s.key.startswith(key)]
        if len(hits) == 1:
            return hits[0]
        raise AnalysisError(f"Serie '{key}' " + (f"ist nicht eindeutig ({len(hits)} Treffer)" if hits
                                                 else "gibt es nicht - 'papierkram recurring --all' listet alle"))

    @staticmethod
    def _counts(run: AnalysisRun, s: RecurringSeries) -> bool:
        """a running periodic debit that is not an own transfer"""
        category = run.series_category(s)
        return (s.direction == "debit" and s.is_periodic and s.status in ("active", "new")
                and s.counterparty.basis != "own_account" and category.kind != "transfer")

    # --- output --------------------------------------------------------------------------
    def _table(self, run: AnalysisRun, series: list[tuple[int, RecurringSeries]], out) -> None:
        counted = [s for _, s in series if self._counts(run, s)]
        out.info(f"Gunnar, {len(series)} wiederkehrende Zahlungen (Daten bis {G.date(run.horizon.isoformat())}); "
                 f"laufende regelmäßige Abbuchungen ohne eigene Umbuchungen: {len(counted)} mit zusammen "
                 f"{G.money(sum(s.annual_cents for s in counted))} pro Jahr.")
        direction = None
        for n, s in series:
            if s.direction != direction:
                direction = s.direction
                out.line("Abbuchungen:" if direction == "debit" else "Eingänge:")
                out.line(f"  {'Nr':>3} {'Gegenpartei':{self.NAME_WIDTH}} {'Intervall':14} {'Betrag':>12} "
                         f"{'pro Jahr':>13} {'seit':7} {'zuletzt':10} {'Status':10} Kategorie")
            out.line(f"  {n:>3} {s.counterparty.name[:self.NAME_WIDTH]:{self.NAME_WIDTH}} {s.interval_label:14} "
                     f"{G.money(s.typical_cents):>12} {G.money(s.annual_cents):>13} {G.month(s.first_seen.isoformat()):7} "
                     f"{G.date(s.last_seen.isoformat()):10} {s.status_label:10} "
                     f"{run.series_category(s).path[:self.CATEGORY_WIDTH]}")
        out.info("Eine Serie mit allen Buchungen: 'papierkram recurring --key <Nr.>'.")

    def _detail(self, run: AnalysisRun, s: RecurringSeries, out) -> None:
        out.info(f"Gunnar, {s.counterparty.name}: {G.money(s.typical_cents)} {s.interval_label} "
                 f"({G.money(s.annual_cents)} pro Jahr), {s.status_label}")
        out.line(f"  Richtung {'Abbuchung' if s.direction == 'debit' else 'Eingang'}, Betrag "
                 f"{ {'fixed': 'fest', 'stepped': 'in Stufen', 'variable': 'schwankend'}[s.amount_kind]}, "
                 f"Kategorie {run.series_category(s).path}, Sicherheit {G.percent(s.confidence)}")
        out.line(f"  {len(s.bookings)} Buchungen {G.date(s.first_seen.isoformat())} bis {G.date(s.last_seen.isoformat())}"
                 + (f", nächste erwartet {G.date(s.next_expected.isoformat())}" if s.next_expected else ""))
        akte = run.series_akte(s)
        if akte:
            out.line(f"  Akte: {akte}")
        for p in s.price_steps:
            out.line(f"  Preisstufe {G.date(p.date.isoformat())}: {G.money(p.old_cents)} → {G.money(p.new_cents)} "
                     f"({G.number(p.pct, 1, signed=True)} %)")
        for a, b in s.double_payments:
            out.line(f"  doppelt im selben Zeitraum: Buchungen {a} und {b}")
        if s.skipped:
            out.line(f"  ausgelassen: {', '.join(G.date(d.isoformat()) for d in s.skipped)}")
        out.line("  Buchungen:")
        for b in reversed(s.bookings):
            out.line(f"    {b.id:>6} {G.date(b.booking_date.isoformat())} {G.money(b.amount_cents):>13}  "
                     f"{' '.join(b.purpose.split())[:self.PURPOSE_WIDTH]}")
        out.line(f"  Schlüssel: {s.key}")

    @staticmethod
    def _dict(run: AnalysisRun, s: RecurringSeries, n: int) -> dict:
        return {"nr": n, "key": s.key, "counterparty": s.counterparty.name, "counterparty_key": s.counterparty.key,
                "direction": s.direction, "interval_months": s.interval_months, "interval": s.interval_label,
                "typical_cents": s.typical_cents, "annual_cents": s.annual_cents, "amount_kind": s.amount_kind,
                "first_seen": s.first_seen.isoformat(), "last_seen": s.last_seen.isoformat(),
                "next_expected": s.next_expected.isoformat() if s.next_expected else None, "status": s.status,
                "confidence": s.confidence, "category": run.series_category(s).path, "akte_key": run.series_akte(s),
                "bookings": len(s.bookings),
                "price_steps": [{"date": p.date.isoformat(), "old_cents": p.old_cents, "new_cents": p.new_cents}
                                for p in s.price_steps],
                "double_payments": [list(p) for p in s.double_payments]}
