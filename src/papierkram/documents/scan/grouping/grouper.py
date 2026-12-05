"""The grouping (stage 'ordnen'): from the page records to the documents of the scan plan.

1. Local pre-work (no API): piles = runs between separators (documents never span a separator); in each
   pile the offerable pages = content pages with a reading, not frozen (in a document decided by hand or
   already filed) and not decided by hand; empty/privacy/unread places become markers; the local proposal
   (LocalProposal) gives likely document starts. The content-less other side of a separator slip (a feed
   holding only the slip) becomes 'trenner' too. A pile whose offerable pages all carry an own earlier verdict
   'unklar'/'dublette' with an unchanged basis (VerdictBasis: the page as the model saw it, the models) is settled:
   no window, no clarification, the verdicts stay. Only something new re-opens it: a page in the pile still to
   be grouped (a new scan, a page taken out of a document, '--inhalt' by hand), a changed reading, another
   model. Changes to frozen documents (filed, merged/split by hand) alone never do - they change only marker
   lines (e.g. 'gehört schon zu D12'), never a page the model could place (measured 2026-12-02: a hand merge
   renumbered one marker line, two unclear pages were asked again for 0.08 USD).
2. Windows across feed boundaries (WindowBuilder, default 40 pages): the model (ordnungs_modell, effort
   high) answers with documents in reading order, duplicates and unplaced pages; documents touching the
   last `overlap` pages of a window are offered again at the start of the next one (carry-over). Every
   answer is cached (WindowCache), validated (WindowAnswer); an unusable answer leaves the window's pages
   as the local proposal, confidence 'niedrig' - never dropped. These text-only calls go out pseudonymised
   (GroupingCall; the cache keeps the real text).
3. Clarification (Clarifier, klaer_modell = Opus, a fresh verification call at effort xhigh with page images) of low-confidence documents, unplaced pages
   and uncertain documents with missing pages.
4. The new plan: frozen documents and manual decisions unchanged; a document with exactly the pages of an
   old one keeps its number and header key, one with the same first page keeps its number; others get new
   numbers (never reused). Duplicates -> disposition 'dublette', unplaced -> 'unklar'.

Batch (gate, GroupingCall): a pile whose next window or clarification waits for the Message Batches API (queued
now or in an open batch) stops there; the other piles go on (so one round queues the next window of EVERY pile).
After all piles: GroupingBatchWait when a pile waited - no plan from a half grouping."""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime

from ...transcription.errors import BatchPendingError
from .answered_document import AnsweredDocument
from .clarifier import Clarifier
from .grouping_batch_wait import GroupingBatchWait
from .grouping_call import GroupingCall
from .grouping_origin import GroupingOrigin
from .grouping_prompt import GroupingPrompt
from .grouping_report import GroupingReport
from .local_proposal import LocalProposal
from .page_disposition import PageDisposition
from .page_view import PageView
from .plan_document import PlanDocument
from .scan_plan import ScanPlan
from .stack_pile import StackPile
from .verdict_basis import VerdictBasis
from .window_builder import WindowBuilder
from .window_cache import WindowCache

log = logging.getLogger("papierkram.documents.scan.grouping")


class Grouper:
    PLACED = "schon einem Dokument zugeordnet"

    def __init__(self, client, cache: WindowCache, *, model: str = "claude-opus-5-5",
                 clarify_model: str = "claude-opus-5-5", effort: str = GroupingPrompt.EFFORT,
                 clarify_effort: str = GroupingPrompt.CLARIFY_EFFORT, size: int = 40, overlap: int = 6, image_source=None, ledger=None,
                 clarify: bool = True, budget=None, pseudonymiser=None, gate=None):
        self.report = GroupingReport()
        self.call = GroupingCall(client, cache, self.report, ledger, budget, pseudonymiser, gate)
        self.model = model
        self.clarify_model = clarify_model
        self.effort = effort
        self.builder = WindowBuilder(size, overlap)
        self.proposal = LocalProposal()
        self.clarifier = Clarifier(self.call, clarify_model, clarify_effort, image_source) if clarify else None
        self.basis = VerdictBasis(model, effort, clarify_model if clarify else "", clarify_effort if clarify else "")

    def run(self, places, plan: ScanPlan) -> tuple[ScanPlan, GroupingReport]:
        views = PageView.all(places)
        frozen = {p: d for d in plan.documents if d.frozen for p in d.pages}
        self.report.frozen_documents = sum(1 for d in plan.documents if d.frozen)
        # a duplicate the grouping found of a page that is frozen now (filed / by hand) stays a duplicate: offered
        # again, the model would see its original only as a marker line and make it a document of its own
        kept = {d.page: d for d in plan.dispositions.values()
                if d.kind == "dublette" and not d.by_hand and d.duplicate_of in frozen}
        markers, offerable, separators = self._classify(views, plan, frozen, kept)
        slip_sides = self._slip_sides(views, plan, separators)
        separators |= slip_sides
        offerable -= slip_sides
        verdicts = self._verdicts(views, plan, offerable)
        documents: list[AnsweredDocument] = []
        unplaced: dict[str, str] = {}
        duplicates: dict[str, tuple[str, str]] = {}
        settled: dict[str, PageDisposition] = {}
        waiting = 0
        for pile in WindowBuilder.piles(views, separators):
            pending = {v.hash for v in pile.views if v.hash in offerable}
            if pending and pending <= verdicts.keys():
                settled.update({page: verdicts[page] for page in pending})
                continue
            try:
                docs, pages, dups = self._pile(pile, offerable, markers)
                if self.clarifier is not None:
                    docs, pages, dups = self.clarifier.run(pile, docs, pages, dups, markers)
            except BatchPendingError as e:
                log.info("grouping pile waits for a batch: %s", e)
                waiting += 1
                continue
            documents += docs
            unplaced.update(pages)
            duplicates.update(dups)
        self.report.settled_pages = len(settled)
        if waiting:
            raise GroupingBatchWait(waiting)
        return self._plan(plan, views, documents, unplaced, duplicates, slip_sides, kept, settled), self.report

    def _verdicts(self, views: list[PageView], plan: ScanPlan, offerable: set[str]) -> dict[str, PageDisposition]:
        """offerable pages whose own earlier verdict 'unklar'/'dublette' still has the basis it was made on"""
        found = {}
        for view in views:
            old = plan.disposition(view.hash)
            if (view.hash in offerable and old is not None and not old.by_hand and old.kind in ("unklar", "dublette")
                    and old.basis and old.basis == self.basis.of(view)):
                found[view.hash] = old
        return found

    @staticmethod
    def _slip_sides(views: list[PageView], plan: ScanPlan, separators: set[str]) -> set[str]:
        """the other side of a separator slip: a page without content ('unklar'/'leer...', not decided by hand)
        in a feed whose remaining pages are all separator pages (the scanner feeds each slip on its own)"""
        sides = set()
        feeds: dict[int, list[PageView]] = {}
        for view in views:
            feeds.setdefault(view.feed_nr, []).append(view)
        for pages in feeds.values():
            if not any(v.hash in separators for v in pages):
                continue
            rest = [v for v in pages if v.hash not in separators]
            manual = [v for v in rest if (d := plan.disposition(v.hash)) is not None and d.by_hand and d.kind]
            if not manual and all(v.kind in ("unklar", "leer", "leer_sicher", "leer_unsicher") for v in rest):
                sides |= {v.hash for v in rest}
        return sides

    # ---- 1. local pre-work
    def _classify(self, views: list[PageView], plan: ScanPlan, frozen: dict, kept: dict | None = None):
        kept = kept or {}
        markers, offerable, separators, seen = {}, set(), set(), set()
        for view in views:
            disposition = plan.disposition(view.hash)
            manual = disposition.kind if disposition is not None and disposition.by_hand else ""
            kind = "inhalt" if manual == "inhalt" and view.kind not in ("trenner",) else view.kind
            if view.hash in seen:
                markers[view.hash] = "dieselbe Seite wie weiter oben (doppelt eingelesen)"
                continue
            seen.add(view.hash)
            if view.blocked:
                markers[view.hash] = "gesperrtes PDF (geht nie an die API, wird lokal abgelegt)"
            elif manual == "trenner" or (kind == "trenner" and not manual):
                separators.add(view.hash)
            elif view.hash in frozen:
                document = next(d for d in plan.documents if view.hash in d.pages)
                markers[view.hash] = f"gehört schon zu {document.ref} ({'abgelegt' if document.filing else 'von Hand'})"
            elif view.hash in kept:
                document = frozen[kept[view.hash].duplicate_of]
                markers[view.hash] = f"Dublette einer Seite von {document.ref} (schon entschieden)"
            elif manual in ("leer", "sichtschutz", "dublette", "unklar"):
                markers[view.hash] = f"von Hand entschieden: {manual}"
            elif kind in ("leer", "leer_sicher"):
                markers[view.hash] = "leere Seite"
            elif kind == "sichtschutz":
                markers[view.hash] = "Sichtschutzmuster"
            elif view.answer is None:
                markers[view.hash] = "nicht gelesen (unklar, ob Inhalt)"
            else:
                offerable.add(view.hash)
        return markers, offerable, separators

    # ---- 2. windows
    def _pile(self, pile: StackPile, offerable: set[str], markers: dict[str, str]):
        pending = [v for v in pile.views if v.hash in offerable]
        starts = self.proposal.starts(pending)
        markers = dict(markers)
        documents: list[AnsweredDocument] = []
        unplaced: dict[str, str] = {}
        duplicates: dict[str, tuple[str, str]] = {}
        known: set[str] = set()
        while pending:
            window = self.builder.window(pile, pending, markers, starts)
            offered = list(window.offered)
            more = len(pending) > len(offered)
            known |= {v.ref for v in offered}
            answer, error = self.call.run(window, model=self.model, effort=self.effort, stage="ordnen", known=known)
            if answer is None:
                for group in self.proposal.documents(offered):
                    documents.append(AnsweredDocument(refs=tuple(v.ref for v in group), confidence="niedrig",
                                                      reason=f"lokaler Vorschlag, die Ordnung schlug fehl ({error})"))
                held: set[str] = set()
            else:
                held = self._held(answer, offered, more)
                documents += [d for d in answer.documents if not set(d.refs) & held]
                unplaced.update({r: why for r, why in answer.unplaced if r not in held})
                duplicates.update({r: (of, why) for r, of, why in answer.duplicates if r not in held})
            for view in offered:
                if view.ref not in held:
                    markers[view.hash] = self.PLACED
            pending = [v for v in pending if v.ref in held or v not in offered]
        return documents, unplaced, duplicates

    def _held(self, answer, offered: list[PageView], more: bool) -> set[str]:
        """refs offered again in the next window: everything of a document (or unplaced/duplicate page) that
        touches the last `overlap` pages - unless that would be the whole window (no progress)"""
        if not more or not self.builder.overlap:
            return set()
        tail = {v.ref for v in offered[-self.builder.overlap:]}
        held = {r for d in answer.documents if set(d.refs) & tail for r in d.refs}
        held |= {r for r, _ in answer.unplaced if r in tail}
        held |= {r for r, _, _ in answer.duplicates if r in tail}
        return set() if offered[0].ref in held else held

    # ---- 4. the new plan
    def _plan(self, old: ScanPlan, views, documents, unplaced, duplicates, slip_sides=frozenset(),
              kept: dict | None = None, settled: dict | None = None) -> ScanPlan:
        by_ref = {v.ref: v for v in views}
        plan = ScanPlan(documents=[d for d in old.documents if d.frozen], separators=old.separators.values(),
                        dispositions=[d for d in old.dispositions.values() if d.by_hand], next_nr=old.next_nr)
        rotations = {d.page: d.rotation for d in old.dispositions.values() if d.rotation is not None}  # always by hand
        exact = {d.pages: d for d in old.documents if not d.frozen}
        first = {d.pages[0]: d for d in old.documents if not d.frozen}
        used: set[int] = set()
        for answered in sorted(documents, key=lambda d: min(by_ref[r].position for r in d.refs)):
            pages = tuple(by_ref[r].hash for r in answered.refs)
            previous = exact.get(pages)
            header = previous.header_key if previous is not None else ""
            if previous is None or previous.nr in used:
                previous = first.get(pages[0])
                header = ""
            nr = previous.nr if previous is not None and previous.nr not in used else plan.new_nr()
            used.add(nr)
            note = answered.reason if answered.confidence != "hoch" or answered.missing else ""
            plan.put_document(PlanDocument(nr=nr, pages=pages, title=answered.title, sender=answered.sender,
                                           date=answered.date, missing=answered.missing, expected=answered.expected,
                                           note=note, confidence=answered.confidence, header_key=header))
        decided = [(page, "trenner", "", "andere Seite eines Trennzettels", "") for page in sorted(slip_sides)]
        decided += [(d.page, "dublette", d.duplicate_of, d.reason, "") for d in (kept or {}).values()]
        decided += [(d.page, d.kind, d.duplicate_of, d.reason, d.basis) for d in (settled or {}).values()]
        decided += [(by_ref[ref].hash, "dublette", by_ref[of].hash, reason, self.basis.of(by_ref[ref]))
                    for ref, (of, reason) in duplicates.items()]
        decided += [(by_ref[ref].hash, "unklar", "", reason, self.basis.of(by_ref[ref]))
                    for ref, reason in unplaced.items()]
        for page, kind, of, reason, basis in decided:
            if page in plan.dispositions:       # a manual decision is never replaced
                continue
            plan.put_disposition(PageDisposition(page, kind, duplicate_of=of, rotation=rotations.get(page),
                                                 reason=reason, basis=basis))
        for page, rotation in rotations.items():    # a manual rotation survives every regrouping
            if page not in plan.dispositions:
                plan.put_disposition(PageDisposition(page, rotation=rotation, by_hand=True))
        keys = [c["key"] for c in self.report.calls]
        plan.origin = GroupingOrigin(model=self.model, prompt_version=GroupingPrompt.VERSION,
                                     input_key=hashlib.sha256("\n".join(keys).encode()).hexdigest(),
                                     date=datetime.now().isoformat(timespec="seconds"),
                                     windows=sum(1 for c in self.report.calls if c["stufe"] == "ordnen"),
                                     clarify_model=self.clarify_model if self.clarifier else "")
        return plan
