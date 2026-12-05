"""The clarification of unclear cases with page images (klaer_modell, Opus: a fresh, differently framed
verification call at effort xhigh that does not see the first answer): a low-confidence document, a page the
model could not place, a lone page that is not sure, or a not-sure document with missing pages next to such
a weak neighbour (which might be the missing page) - each together with its neighbouring documents in the
pile. The
cluster's pages are offered again, now with the images of the pages in question (upright, downscaled);
the answer replaces the cluster. An unusable answer leaves the first grouping as it was.
A cluster whose call waits for the Message Batches API (BatchPendingError) does not stop the others: every
cluster of the pile is asked (queued) in the same round, then the first wait is raised."""
from __future__ import annotations

import logging

from ...transcription.errors import BatchPendingError
from .answered_document import AnsweredDocument
from .grouping_call import GroupingCall
from .grouping_window import GroupingWindow
from .page_view import PageView
from .stack_pile import StackPile

log = logging.getLogger("papierkram.documents.scan.grouping")


class Clarifier:
    def __init__(self, call: GroupingCall, model: str, effort: str, image_source, max_images: int = 12,
                 max_pages: int = 30):
        self.call = call
        self.model = model
        self.effort = effort
        self.image_source = image_source        # callable(PageView) -> JPEG bytes | None
        self.max_images = max_images
        self.max_pages = max_pages

    @staticmethod
    def weak(unit) -> bool:
        """an unplaced page, a low-confidence document or a lone page that is not sure"""
        if unit[0] == "page":
            return True
        document = unit[1]
        return document.confidence == "niedrig" or (len(document.refs) == 1 and document.confidence != "hoch")

    def _asked(self, units, i) -> bool:
        """weak units; a not-sure document with missing pages only when a weak neighbour might hold one of them
        (measured: clarifying every such document doubled the cost without changing a grouping)"""
        unit = units[i]
        if self.weak(unit):
            return True
        document = unit[1]
        if not document.missing or document.confidence == "hoch":
            return False
        return any(self.weak(units[j]) for j in (i - 1, i + 1) if 0 <= j < len(units))

    def _partners(self, units, by_ref) -> dict[int, set[int]]:
        """a document with missing pages and a not-sure document of the same sender elsewhere in the pile (not
        a neighbour): the missing pages may lie far away (measured: a contract whose first and last sheet
        wrapped a stack of payslips, 40 pages apart - two windows never saw them together)"""
        found: dict[int, set[int]] = {}
        for i, unit in enumerate(units):
            if unit[0] != "doc" or not unit[1].missing:
                continue
            sender = self._sender_key(unit[1], by_ref)
            partners = {j for j, other in enumerate(units)
                        if abs(j - i) > 1 and other[0] == "doc" and sender
                        and self._sender_key(other[1], by_ref) == sender
                        and (other[1].confidence != "hoch" or other[1].missing)}
            if partners and sum(len(self._refs(units[j])) for j in partners | {i}) <= self.max_pages:
                found[i] = partners
        return found

    @staticmethod
    def _sender_key(document: AnsweredDocument, by_ref) -> str:
        """first significant word of the sender the model named, else of the first page's reading"""
        sender = document.sender or str(by_ref[document.refs[0]].field("absender"))
        words = [w for w in "".join(c if c.isalnum() else " " for c in sender.lower()).split()
                 if w not in ("der", "die", "das", "gmbh", "ag")]
        return words[0] if words else ""

    def run(self, pile: StackPile, documents: list[AnsweredDocument], unplaced: dict[str, str],
            duplicates: dict[str, tuple[str, str]], markers: dict[str, str]):
        by_ref = {v.ref: v for v in pile.views}
        units = [("doc", d) for d in documents] + [("page", ref) for ref in unplaced]
        units.sort(key=lambda u: min(by_ref[r].position for r in self._refs(u)))
        asked = {i for i, u in enumerate(units) if self._asked(units, i)}
        groups: list[set[int]] = []
        for i in sorted(asked):
            members = {j for j in (i - 1, i, i + 1) if 0 <= j < len(units)}
            if sum(len(self._refs(units[j])) for j in members) > self.max_pages:
                members = {i}
            groups.append(members)
        for i, partners in self._partners(units, by_ref).items():
            groups.append({i} | partners)
            asked |= {i} | partners
        if not groups:
            return documents, unplaced, duplicates
        clusters: list[list[int]] = []
        for group in groups:                    # union of overlapping groups
            joined = set(group)
            for other in [c for c in clusters if joined & set(c)]:
                joined |= set(other)
                clusters.remove(other)
            clusters.append(sorted(joined))
        clusters.sort()
        replaced: dict[int, tuple] = {}
        waits: list[BatchPendingError] = []
        for cluster in clusters:
            try:
                result = self._ask(pile, [units[j] for j in cluster], [j for j in cluster if j in asked],
                                   units, by_ref, markers, duplicates)
            except BatchPendingError as e:
                waits.append(e)
                continue
            if result is not None:
                replaced[cluster[0]] = result
                for j in cluster[1:]:
                    replaced[j] = None
        if waits:
            raise waits[0]
        new_documents, new_unplaced = [], {}
        for i, unit in enumerate(units):
            if i in replaced:
                if replaced[i] is not None:
                    docs, pages, dups = replaced[i]
                    new_documents += docs
                    new_unplaced.update(pages)
                    duplicates.update(dups)
                continue
            if unit[0] == "doc":
                new_documents.append(unit[1])
            else:
                new_unplaced[unit[1]] = unplaced[unit[1]]
        return new_documents, new_unplaced, duplicates

    def _ask(self, pile, cluster_units, asked_idx, units, by_ref, markers, duplicates):
        refs = [r for u in cluster_units for r in self._refs(u)]
        views = sorted((by_ref[r] for r in refs), key=lambda v: v.position)
        first, last = views[0].position, views[-1].position
        span = tuple(v for v in pile.views if first <= v.position <= last)
        offered = {v.position for v in views}
        window = GroupingWindow(
            span=span, offered=tuple(views),
            markers=tuple((v.position, markers.get(v.hash, "gehört zu einem anderen Dokument (nicht Teil der Klärung)"))
                          for v in span if v.position not in offered),
            pile_start=False, pile_end=False, scans_end=False)
        wanted = [r for j in asked_idx for r in self._refs(units[j])]
        images = []
        for ref in sorted(set(wanted), key=lambda r: by_ref[r].position)[:self.max_images]:
            jpeg = self.image_source(by_ref[ref]) if self.image_source else None
            if jpeg:
                images.append((ref, jpeg))
        answer, error = self.call.run(window, model=self.model, effort=self.effort, stage="ordnen_klaeren",
                                      images=images, known=set(by_ref))
        if answer is None:
            log.warning("clarification %s..%s unusable, first grouping kept: %s", views[0].ref, views[-1].ref, error)
            return None
        documents = [AnsweredDocument(**{**d.__dict__, "reason": ("Klärung mit Bild: " + d.reason).strip()})
                     for d in answer.documents]
        return documents, {r: reason for r, reason in answer.unplaced}, \
            {r: (of, reason) for r, of, reason in answer.duplicates}

    @staticmethod
    def _refs(unit) -> tuple[str, ...]:
        return unit[1].refs if unit[0] == "doc" else (unit[1],)
