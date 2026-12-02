"""What 'papierkram eingang' did (or would do) with every file, grouped by way (InboxRoute): bank import,
archive via the API, archive without the API, already archived, waiting, raw scanner feeds (they stay for
'papierkram scan lauf'), staying - one line per file with
the reason why it stays or the estimated cost. Above COMPACT_ABOVE files a group that went well shows a few
names only (--ausfuehrlich: all); what stays is always named file by file. The bank import's own lines
(accounts, new bookings, warnings) follow in a run; the intake's report (IntakeReportText) comes after
this, written by IntakeOutput."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from ..core.data_dir import DataDir
from ..documents.intake.cost_estimate import CostEstimate
from ..documents.intake.intake_file_result import IntakeFileResult
from ..documents.intake.intake_report import IntakeReport
from .inbox_bank_file import InboxBankFile
from .inbox_route import InboxRoute


class InboxSortReport:
    COMPACT_ABOVE = 40
    NAMES_SHOWN = 5

    def __init__(self, data_dir: DataDir, quick_inbox: Path | None, bank: list[InboxBankFile],
                 intake: IntakeReport, dry_run: bool, scans: list[Path] | None = None):
        self.data_dir = data_dir
        self.quick_inbox = quick_inbox
        self.bank = bank
        self.intake = intake
        self.dry_run = dry_run
        self.routes = ([self._bank_route(b) for b in bank] + [self._document_route(r) for r in intake.results]
                       + [InboxRoute(self.shown_path(p), InboxRoute.SCAN) for p in scans or ()])

    # --- the ways ----------------------------------------------------------------------------------------
    def _bank_route(self, item: InboxBankFile) -> InboxRoute:
        shown = self.shown_path(item.path)
        if not item.taken:
            return InboxRoute(shown, InboxRoute.BANK_STAYS, item.stays_reason)
        r = item.result
        what = "bereits importiert" if r.status == r.KNOWN else f"{r.rows} Buchungen"
        return InboxRoute(shown, InboxRoute.BANK, f"{item.verdict.label}, {what}",
                          removed=not self.dry_run and not item.path.exists())

    def _document_route(self, r: IntakeFileResult) -> InboxRoute:
        S = IntakeFileResult
        shown = self.shown_text(r.source)
        if r.status == S.WAITING or r.preview == S.P_WAIT:
            why = r.note or {S.WAIT_BUDGET: "Budget erreicht", S.WAIT_LIMIT: "--limit"}.get(r.wait_reason, "")
            return InboxRoute(shown, InboxRoute.WAITING, why, r.estimated_usd)
        if r.status == S.KNOWN or r.preview in (S.P_KNOWN, S.P_TWIN):
            return InboxRoute(shown, InboxRoute.KNOWN, r.note, removed=r.source_removed)
        stored = r.status == S.STORED or (r.status == S.CHECKED and r.preview in (S.P_NEW, S.P_VERSION)
                                          and not r.reason)
        if not stored:
            return InboxRoute(shown, InboxRoute.STAYS, r.reason or r.status)
        if r.route == "lokal" or r.version_of is not None:
            return InboxRoute(shown, InboxRoute.LOCAL, self._local_reason(r), removed=r.source_removed)
        usd = r.cost_usd if r.status == S.STORED else r.estimated_usd
        note = "lokal gelesen, nur der Kopf über die API" if r.header_only else ""
        return InboxRoute(shown, InboxRoute.API, note, usd, removed=r.source_removed)

    @staticmethod
    def _local_reason(r: IntakeFileResult) -> str:
        if r.version_of is not None:
            return f"Fassung von {r.version_of[:8]}, ohne API-Aufruf"
        if r.private_name:
            return f"Name auf der privaten Liste ('{r.private_name}')"
        if r.no_transcript:
            return f"ohne Abschrift: {r.no_transcript}"
        return ""

    # --- names ---------------------------------------------------------------------------------------------
    def shown_path(self, path: Path) -> str:
        """a file of the quick inbox as '<its folder name>/<path in it>', one of the data dir as 'daten/...'"""
        path = Path(path)
        for folder in (self.quick_inbox, self.data_dir.root):
            if folder is None:
                continue
            try:
                return f"{folder.name}/{path.resolve().relative_to(folder).as_posix()}"
            except ValueError:
                continue
        return str(path)

    def shown_text(self, source: str) -> str:
        """an intake result's source (relative to the data dir, or absolute) shown like shown_path"""
        path = Path(source)
        return self.shown_path(path if path.is_absolute() else self.data_dir.root / path)

    # --- text and JSON -------------------------------------------------------------------------------------
    @property
    def ok(self) -> bool:
        """no bank file stays (the intake's own failures count in IntakeOutput)"""
        return not any(r.route == InboxRoute.BANK_STAYS for r in self.routes)

    @property
    def imported_any(self) -> bool:
        return not self.dry_run and any(b.result is not None and b.result.status == b.result.IMPORTED
                                        for b in self.bank)

    def folders(self) -> str:
        quick = f"{self.quick_inbox}" if self.quick_inbox is not None else "kein Eingang inbox/ ([eingang] ordner)"
        return f"{quick}, daten/inbox/, daten/inbox/dokumente/ (mit lokal/)"

    def lines(self, detailed: bool = False) -> list[str]:
        if not self.routes:
            return []
        verb = "Vorschau, nichts geändert" if self.dry_run else "einsortiert"
        lines = [f"Gunnar, im Eingang lagen {len(self.routes)} Datei(en) - {verb}.", f"  Ordner: {self.folders()}"]
        compact = len(self.routes) > self.COMPACT_ABOVE and not detailed
        for route in InboxRoute.ORDER:
            group = [r for r in self.routes if r.route == route]
            if not group:
                continue
            lines.append(f"{InboxRoute.title(route, self.dry_run)} ({self._count(group)}):")
            shown = group
            if compact and route not in (InboxRoute.STAYS, InboxRoute.BANK_STAYS):
                shown = group[:self.NAMES_SHOWN]
            lines += [self._line(r) for r in shown]
            if len(shown) < len(group):
                lines.append(f"  … und {len(group) - len(shown)} weitere (alle mit --ausfuehrlich)")
        if not self.dry_run:
            details = [line for b in self.bank if b.result is not None and b.result.status == b.result.IMPORTED
                       for line in b.result.lines()]
            if details:
                lines += ["Bankimport im Einzelnen:", *(f"  {line}" for line in details)]
        if self.intake.results:
            lines.append("Archiv im Einzelnen:")
        return lines

    def _count(self, group: list[InboxRoute]) -> str:
        usd = [r.estimated_usd for r in group if r.estimated_usd is not None]
        if not usd:
            return str(len(group))
        word = "geschätzt" if self.dry_run else "zusammen"
        return f"{len(group)}, {word} {CostEstimate.text(sum(usd, Decimal(0)))}"

    def _line(self, r: InboxRoute) -> str:
        parts = [r.reason] if r.reason else []
        if r.estimated_usd is not None:
            parts.append(CostEstimate.text(r.estimated_usd))
        if not self.dry_run and r.route in (InboxRoute.BANK, InboxRoute.API, InboxRoute.LOCAL, InboxRoute.KNOWN) \
                and not r.removed:
            parts.append("liegt noch im Eingang (siehe unten)")
        return f"  {r.file}" + (f" - {'; '.join(parts)}" if parts else "")

    def to_dict(self) -> dict:
        return {"vorschau": self.dry_run,
                "schneller_eingang": str(self.quick_inbox) if self.quick_inbox is not None else None,
                "dateien": [r.to_dict() for r in self.routes],
                "bank": [{"datei": self.shown_path(b.path),
                          "erkannt": b.verdict.to_dict() if b.verdict is not None else None,
                          "ergebnis": b.result.to_dict() if b.result is not None else None,
                          "bleibt_weil": b.stays_reason or None} for b in self.bank]}
