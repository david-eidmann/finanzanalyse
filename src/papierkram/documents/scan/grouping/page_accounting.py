"""Exactly one final status for every page place of the scan (page n of D | leer | sichtschutz | trenner |
dublette | unklar), the invariant check and the summary numbers.

Precedence: a manual decision in the plan (disposition by hand) > the grouping (document membership,
grouping dispositions) > the reading > the cheap check > the local class (the last three are
PageRecord.kind). A content page in no document, a page in two documents, a page whose text was never read
- all are 'unklar', never dropped. A manual 'inhalt' only lifts the record's empty class; the page is then
a document page if a document holds it, else 'unklar'. A page hash that occurs at a second place (the same
sheet fed twice byte-identically) is a 'dublette' of its first place."""
from __future__ import annotations

from dataclasses import replace

from .accounting_summary import AccountingSummary
from .chunk_labels import ChunkLabels
from .page_status import PageStatus
from .page_view import PageView
from .scan_plan import ScanPlan


class PageAccounting:
    BASE = {"leer": "leer", "leer_sicher": "leer", "sichtschutz": "sichtschutz", "trenner": "trenner"}

    def __init__(self, places, plan: ScanPlan, separator_mode: str = "danach", feeds: int | None = None):
        self.views = places if places and isinstance(places[0], PageView) else PageView.all(places)
        self.plan = plan
        self.problems: list[str] = []
        self._feeds = feeds if feeds is not None else len({v.feed_nr for v in self.views})
        self._statuses = self._decide()
        self._by_hash = {}
        for status in self._statuses:
            self._by_hash.setdefault(status.hash, status)
        self.chunks = ChunkLabels(self.views, self._statuses, plan, separator_mode)

    # ---- queries
    def statuses(self) -> list[PageStatus]:
        return list(self._statuses)

    def status(self, page_hash: str) -> PageStatus | None:
        return self._by_hash.get(page_hash)

    def document_pages(self, nr: int) -> list[PageStatus]:
        pages = [s for s in self._statuses if s.status == "dokument" and s.document == nr]
        return sorted(pages, key=lambda s: s.index)

    def summary(self) -> AccountingSummary:
        count = {key: 0 for key in PageStatus.STATUSES}
        for status in self._statuses:
            count[status.status] += 1
        documents = [d for d in self.plan.documents if self.document_pages(d.nr)]
        return AccountingSummary(
            feeds=self._feeds, pages=len(self._statuses), documents=len(documents),
            document_pages=count["dokument"], empty=count["leer"], privacy=count["sichtschutz"],
            separators=count["trenner"], duplicates=count["dublette"],
            missing_pages=sum(len(d.missing) for d in documents), unclear=count["unklar"],
            open_documents=sum(1 for d in documents if self.chunks.label(d.nr).open),
            problems=len(self.problems))

    # ---- decision
    def _decide(self) -> list[PageStatus]:
        in_docs: dict[str, list[int]] = {}
        for document in self.plan.documents:
            for page in document.pages:
                in_docs.setdefault(page, []).append(document.nr)
        known = {v.hash for v in self.views}
        for page, numbers in sorted(in_docs.items()):
            if page not in known:
                self.problems.append(f"D{numbers[0]} enthält die Seite {page[:12]}, die in keinem Scan vorkommt")
        first_place: dict[str, PageView] = {}
        statuses = []
        for view in self.views:
            if view.hash in first_place:
                statuses.append(self._make(view, "dublette", "lokal", duplicate_of=view.hash,
                                           problem=f"gleiche Seite wie {first_place[view.hash].ref}"))
                continue
            first_place[view.hash] = view
            statuses.append(self._one(view, in_docs.get(view.hash, [])))
        # the page index inside each document: its order in the plan, counting only its document pages
        member = {s.hash: s.document for s in statuses if s.status == "dokument"}
        index: dict[str, int] = {}
        for document in self.plan.documents:
            n = 0
            for page in document.pages:
                if member.get(page) == document.nr:
                    n += 1
                    index[page] = n
        return [replace(s, index=index.get(s.hash)) if s.status == "dokument" else s for s in statuses]

    def _one(self, view: PageView, numbers: list[int]) -> PageStatus:
        disposition = self.plan.disposition(view.hash)
        manual = disposition is not None and disposition.by_hand
        if manual and disposition.kind in disposition.FINAL:
            if numbers:
                self.problems.append(f"{view.ref}: von Hand '{disposition.kind}', steht aber in D{numbers[0]}")
            return self._make(view, disposition.kind, "hand", duplicate_of=disposition.duplicate_of)
        if len(numbers) > 1:
            problem = f"{view.ref} steht in mehreren Dokumenten: " + ", ".join(f"D{n}" for n in numbers)
            self.problems.append(problem)
            return self._make(view, "unklar", "ordnung", problem=problem)
        if numbers:
            return self._make(view, "dokument", "ordnung", document=numbers[0])
        if disposition is not None and disposition.kind in disposition.FINAL:
            return self._make(view, disposition.kind, "ordnung", duplicate_of=disposition.duplicate_of)
        kind = "inhalt" if disposition is not None and disposition.kind == "inhalt" else view.kind
        source = "hand" if kind == "inhalt" and disposition is not None else ("lesen" if view.answer else "lokal")
        if kind in self.BASE:
            return self._make(view, self.BASE[kind], source)
        return self._make(view, "unklar", source)

    def _make(self, view: PageView, status: str, source: str, document: int | None = None,
              duplicate_of: str = "", problem: str = "") -> PageStatus:
        disposition = self.plan.disposition(view.hash)
        rotation = disposition.rotation if disposition is not None and disposition.rotation is not None \
            else view.rotation
        return PageStatus(hash=view.hash, ref=view.ref, position=view.position, status=status, source=source,
                          rotation=rotation, document=document, duplicate_of=duplicate_of, problem=problem)
