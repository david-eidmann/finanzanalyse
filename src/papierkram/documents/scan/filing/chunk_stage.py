"""Stage 'bereich' of 'scan lauf' (no API): the chunk label of every filed document of the plan, in hindsight.
The label is ChunkLabels' (the next separator after the document in scan order, or 'offen'); where the archived
sidecar says something else, ChunkService.set_chunk / mark_open rewrites its header and indexes it - a later run
that ingested the separator completes the open documents without any call.

A label set by hand ('papierkram dokumente bereich') is never overwritten: the plan's filing state records the
label this stage (or the filing) last wrote (FilingState.area, '' = open/none); a sidecar whose 'bereich'
differs from it was changed by hand and is left alone (named in the report). A document Gunnar took out of the
archive (PlanView.accounting.removed) is only counted; 'nicht im Archiv' is left for a filed document that is
missing without a removal record - a real fault."""
from __future__ import annotations

from dataclasses import replace

from ...archive.archive_session import ArchiveSession
from ...archive.chunk_service import ChunkService
from ..scan_report import ScanReport
from ..scan_run_context import ScanRunContext
from .filing_report import FilingReport
from .plan_view import PlanView


class ChunkStage:
    name = "bereich"

    def __init__(self, run: ScanRunContext):
        self.rc = run
        self.report = FilingReport(self.name)

    def run(self, report: ScanReport) -> None:
        report.stage_reports[self.name] = self.report
        view = PlanView(self.rc.store, self.rc.settings.separator_side)
        filed = [d for d in view.plan.documents if d.filing is not None and d.filing.path]
        if not filed:
            return
        session = ArchiveSession(self.rc.ctx, quiet=True)
        chunks = ChunkService(session)
        for doc in filed:
            if doc.nr in view.accounting.removed:
                self.report.counts[FilingReport.REMOVED] += 1
                continue
            stored = session.store.find(doc.filing.sha256)
            if stored is None:
                self.report.count("nicht im Archiv", doc.ref, f"{doc.filing.path} fehlt im Archiv")
                continue
            header = stored.header
            if header.bereich != doc.filing.area:
                self.report.count("von Hand gesetzt", doc.ref, f"Bereich {header.bereich or 'leer'!s} von Hand - "
                                  "bleibt so")
                continue
            label = view.accounting.chunks.label(doc.nr)
            if label.open or not label.code:
                if header.bereich_offen:
                    self.report.counts["offen"] += 1
                    continue
                chunks.mark_open(stored)
                self.report.count("offen gesetzt", doc.ref, "Trennzettel noch nicht gescannt")
                area = ""
            else:
                if header.bereich == label.code and header.bereich_text == label.text and not header.bereich_offen:
                    self.report.counts["Bereich stimmt"] += 1
                    continue
                chunks.set_chunk(stored, label.code, label.text)
                self.report.count("Bereich gesetzt", doc.ref, f"{label.code} {label.text}".strip())
                area = label.code
            if area != doc.filing.area:
                view.put(replace(doc, filing=replace(doc.filing, area=area)))
