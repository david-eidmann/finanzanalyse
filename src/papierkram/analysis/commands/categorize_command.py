"""papierkram categorize [--explain ID | --set ID PFAD | --unset ID | --unclear [N]] [--json]

Without an option: apply regeln/ to every booking and print a short summary."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..analysis_error import AnalysisError
from ..categorize_result import CategorizeResult
from ..categorize_service import CategorizeService
from ..german_format import GermanFormat
from ..rules_root import RulesRoot


class CategorizeCommand(Command):
    UNCLEAR_DEFAULT = 30
    PURPOSE_WIDTH = 60

    def configure(self, parser):
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--explain", type=int, metavar="ID", help="erklären, warum eine Buchung wo steht")
        mode.add_argument("--set", nargs=2, metavar=("ID", "KATEGORIE"),
                          help="Buchung von Hand einer Kategorie zuordnen, z. B. --set 123 \"Versicherung/Kfz\"")
        mode.add_argument("--unset", type=int, metavar="ID", help="manuelle Zuordnung einer Buchung entfernen")
        mode.add_argument("--unclear", type=int, nargs="?", const=self.UNCLEAR_DEFAULT, metavar="N",
                          help=f"die N größten unklaren Buchungen zeigen (Standard {self.UNCLEAR_DEFAULT})")
        parser.add_argument("--json", action="store_true", help="Zusammenfassung maschinenlesbar ausgeben")

    def run(self, args, ctx) -> int:
        service = CategorizeService(ctx.database, RulesRoot.from_context(ctx))
        result = service.run()
        out = ctx.output
        if args.explain is not None:
            self._explain(service, args.explain, out)
        elif args.set is not None:
            self._set(service, args.set, out)
        elif args.unset is not None:
            self._unset(service, args.unset, out)
        elif args.unclear is not None:
            self._unclear(service, args.unclear, out)
        elif args.json:
            out.line(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        else:
            self._summary(result, out)
        return 0

    # --- modes -------------------------------------------------------------------------
    @staticmethod
    def _summary(r: CategorizeResult, out) -> None:
        by_rule = r.bookings - r.unclear - r.manual
        out.info(f"Gunnar, {r.bookings} Buchungen kategorisiert: {by_rule} per Regel, {r.manual} manuell, "
                 f"{r.unclear} unklar ({GermanFormat.percent(r.unclear_share, 1)} der Buchungen, "
                 f"{GermanFormat.percent(r.unclear_volume_share, 1)} des Umsatzes ohne eigene Umbuchungen: "
                 f"{GermanFormat.money(r.unclear_volume_cents)} von {GermanFormat.money(r.total_volume_cents)}).")
        if r.unclear_counterparties:
            out.info("Größte unklare Gegenparteien (Betrag absolut):")
            for c in r.unclear_counterparties:
                out.info(f"  {c.name[:40]:40} {c.bookings:5}x {GermanFormat.money(c.volume_cents):>15}")
        if r.unmatched_rules:
            out.info(f"Regeln ohne Treffer ({len(r.unmatched_rules)}): {', '.join(r.unmatched_rules)}")
        out.info("Unklare Buchungen: 'papierkram categorize --unclear', Erklärung: 'papierkram categorize --explain <ID>'.")

    @classmethod
    def _explain(cls, service: CategorizeService, booking_id: int, out) -> None:
        b = cls._booking(service, booking_id)
        out.info(f"Buchung {b.id} vom {GermanFormat.date(b.booking_date.isoformat())} auf Konto {b.account_id} "
                 f"({b.account_kind}): {GermanFormat.money(b.amount_cents)}")
        for label, value in (("Buchungstext", b.booking_text), ("Gegenpartei (Bank)", b.counterparty_name),
                             ("IBAN", b.counterparty_iban), ("Gläubiger-ID", b.creditor_id),
                             ("Mandat", b.mandate_reference), ("Verwendungszweck", b.purpose)):
            if value:
                out.info(f"  {label}: {value}")
        out.info("Gegenpartei:")
        out.lines(service.resolver.explain(b))
        out.info("Regeln:")
        out.lines(service.categorizer.explain(b, service.resolver.resolve(b)))
        a = service.assignments([b])[b.id]
        if a.assigned_by == "manual":
            out.info(f"Manuell zugeordnet: '{a.category.path}' - das gilt"
                     + (f" (statt '{a.rule_category.path}' aus Regel '{a.rule_name}')." if a.rule_name else "."))
        out.info(f"Ergebnis: '{a.category.path}'.")

    @classmethod
    def _set(cls, service: CategorizeService, values: list[str], out) -> None:
        booking_id = cls._id(values[0])
        b = cls._booking(service, booking_id)
        category = service.rule_set.category(values[1])
        if service.store.set_manual(b.id, category):
            out.info(f"Gunnar, Buchung {b.id} steht jetzt manuell in '{category.path}'; Regeln ändern das nicht mehr.")
        else:
            out.info(f"Gunnar, Buchung {b.id} stand schon manuell in '{category.path}'.")

    @classmethod
    def _unset(cls, service: CategorizeService, booking_id: int, out) -> None:
        b = cls._booking(service, booking_id)
        if service.store.clear_manual(b.id):
            a = service.assignments([b])[b.id]
            out.info(f"Gunnar, manuelle Zuordnung von Buchung {b.id} entfernt; sie steht jetzt in "
                     f"'{a.category.path}'" + (f" (Regel '{a.rule_name}')." if a.rule_name else "."))
        else:
            out.info(f"Gunnar, Buchung {b.id} hatte keine manuelle Zuordnung.")

    @classmethod
    def _unclear(cls, service: CategorizeService, count: int, out) -> None:
        if count < 1:
            raise AnalysisError(f"--unclear {count}: Anzahl ab 1 erwartet")
        assignments = service.assignments()
        unclear = [b for b in service.bookings if assignments[b.id].category.is_unclear]
        unclear.sort(key=lambda b: (-abs(b.amount_cents), b.id))
        out.info(f"Gunnar, {len(unclear)} unklare Buchungen, die {min(count, len(unclear))} größten:")
        for b in unclear[:count]:
            purpose = " ".join(b.purpose.split())[:cls.PURPOSE_WIDTH]
            name = service.resolver.resolve(b).name[:30]
            out.info(f"  {b.id:6} {GermanFormat.date(b.booking_date.isoformat())} "
                     f"{GermanFormat.money(b.amount_cents):>14}  {name:30}  {purpose}")

    # --- helpers -----------------------------------------------------------------------
    @staticmethod
    def _id(text: str) -> int:
        try:
            return int(text)
        except ValueError:
            raise AnalysisError(f"Buchungsnummer {text!r}: ganze Zahl erwartet") from None

    @staticmethod
    def _booking(service: CategorizeService, booking_id: int):
        found = next((b for b in service.bookings if b.id == booking_id), None)
        if found is None:
            raise AnalysisError(f"Buchung {booking_id} gibt es nicht")
        return found
