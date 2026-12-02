"""Blocked feeds (local-only folder, private name, bank rule, --lokal) in the stage 'ablegen': never read by any
model, so no transcript and no splitting by content. Each run of pages between separator slips (local class
'trenner'; in practice a slip is its own feed) becomes ONE local document without transcript (the archive's
'Lokal ohne Abschrift' path: IntakeSource(local=True)); pages the local detector calls leer_sicher are left
out, the rotation is the local one where it is sure (else as scanned). The scan note says so.

A filed segment enters the plan as a document of its own with its filing state (frozen: the grouping never
touches it), so its pages are accounted for and a rerun files nothing twice."""
from __future__ import annotations

from ...archive.provenance import Provenance
from ...intake.intake_presets import IntakePresets
from ...intake.intake_source import IntakeSource
from ..feed_record import FeedRecord
from ..grouping.plan_document import PlanDocument
from ..local.local_findings import LocalFindings
from .assembly_page import AssemblyPage
from .planned_pages import PlannedPages


class BlockedFeedFiling:
    def __init__(self, stage, view, intake, staged: list):
        self.stage = stage
        self.view = view
        self.intake = intake
        self.staged = staged
        self.report = stage.report

    def run(self) -> None:
        batch = []
        for feed in self.view.store.feeds():
            if not feed.blocked:
                continue
            for n, (segment, left_out) in enumerate(self.segments(feed), 1):
                item = self._prepare(feed, n, segment, left_out)
                if item is not None:
                    batch.append(item)
        if not batch:
            return
        results = self.intake.file([source for _, _, _, source in batch])
        for (feed, ref, pages, source), result in zip(batch, results):
            state = self.stage.settle(ref, result, tuple(p.hash for p in pages), "")
            if state is None:
                continue
            doc = PlanDocument(nr=self.view.plan.new_nr(), pages=tuple(p.hash for p in pages), title=feed.name,
                               note=f"gesperrter Stapel: {feed.blocked}", confidence="hoch", filing=state)
            self.view.put(doc)
        self.view.reload()

    def segments(self, feed: FeedRecord) -> list[tuple[list[AssemblyPage], list[int]]]:
        """(pages, numbers left out as leer_sicher) per run of pages between separator pages"""
        segments, pages, left_out, seen = [], [], [], set()
        for number, page_hash in enumerate(feed.pages, 1):
            record = self.view.store.page(page_hash)
            local = record.local if record is not None else None
            kind = local.kind if local is not None else LocalFindings.INHALT
            if kind == LocalFindings.TRENNER:
                if pages:
                    segments.append((pages, left_out))
                pages, left_out = [], []
                continue
            if kind == LocalFindings.LEER_SICHER:
                left_out.append(number)
                continue
            if page_hash in seen:
                continue
            seen.add(page_hash)
            rotation = local.rotation if local is not None and local.rotation_sure and local.rotation else 0
            pages.append(AssemblyPage(feed, number, rotation, page_hash))
        if pages:
            segments.append((pages, left_out))
        return segments

    def _prepare(self, feed: FeedRecord, n: int, pages: list[AssemblyPage], left_out: list[int]):
        ref = f"Stapel {feed.nr}" + (f" Teil {n}" if n > 1 else "")
        filed = [d for p in pages for d in self.view.plan.documents_of(p.hash)]
        if any(d.filing is not None for d in filed):
            self.report.counts["schon abgelegt"] += 1
            return None
        if filed:
            self.report.count("Konflikt", ref, "Seiten stehen schon in " + ", ".join(sorted({d.ref for d in filed}))
                              + " - nicht abgelegt")
            return None
        numbers = [p.number for p in pages]
        path = self.stage.assembler.assemble(pages, self.view.store.paths.staging / f"gesperrt-{feed.nr}-{n}.pdf")
        self.staged.append(path)
        note = f"gesperrter Stapel ({feed.blocked}): nie an ein Modell gesendet, ohne Abschrift, Drehung nur wo lokal sicher"
        if left_out:
            note += "; sicher leere Seiten weggelassen: " + PlannedPages.page_text(left_out)
        stem = feed.file.rsplit(".", 1)[0]
        source = IntakeSource(path, IntakeSource.FILE, local=True, remove_after=False,
                              original_name=f"{stem} S{PlannedPages.page_text(numbers).replace(',', '+')}.pdf",
                              presets=IntakePresets(scan_hinweis=note),
                              provenance=Provenance.scan(feed.file, PlannedPages.page_text(numbers),
                                                         self.stage.scanned(feed)))
        return feed, ref, pages, source
