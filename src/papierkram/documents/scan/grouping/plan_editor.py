"""The manual fix operations on the scan plan (the commands 'scan trennen|verbinden|seite|trenner' call these).

Every operation marks what it touched as von_hand (the grouping never changes it again), keeps the plan's
invariants (a page in at most one document, numbers never reused) and raises ScanError for a wrong
reference. A changed document loses its cached header key (PlanDocument.changed) and a filed one is marked
outdated, so the next 'scan lauf' renews header and filing. The caller saves the plan."""
from __future__ import annotations

from dataclasses import replace

from ..scan_error import ScanError
from .page_disposition import PageDisposition
from .page_view import PageView
from .plan_document import PlanDocument
from .plan_separator import PlanSeparator
from .scan_plan import ScanPlan


class PlanEditor:
    ROTATIONS = (0, 90, 180, 270)

    def __init__(self, plan: ScanPlan, places):
        self.plan = plan
        views = places if places and isinstance(places[0], PageView) else PageView.all(places)
        self._by_ref = {v.ref: v for v in views}
        self._order = {}
        for v in views:
            self._order.setdefault(v.hash, v.position)

    # ---- references
    def page(self, ref: str) -> PageView:
        view = self._by_ref.get(str(ref).strip())
        if view is None:
            raise ScanError(f"Seite {ref!r} gibt es nicht (Form: <PDF-Nr>.<Seite>, z. B. 12.3)")
        return view

    def document(self, ref) -> PlanDocument:
        text = str(ref).strip().upper().removeprefix("D")
        if not text.isdigit() or self.plan.document(int(text)) is None:
            raise ScanError(f"Dokument {ref!r} gibt es nicht im Stapelplan")
        return self.plan.document(int(text))

    # ---- operations
    def split(self, document_ref, page_ref) -> PlanDocument:
        """a new document starts at the page: it and the pages after it (in the document's order) move"""
        document = self.document(document_ref)
        page = self.page(page_ref)
        if page.hash not in document.pages:
            raise ScanError(f"Seite {page.ref} gehört nicht zu {document.ref}")
        cut = document.pages.index(page.hash)
        if cut == 0:
            raise ScanError(f"Seite {page.ref} ist schon die erste Seite von {document.ref}")
        self.plan.put_document(document.changed(pages=document.pages[:cut], missing=(), expected=None))
        new = PlanDocument(nr=self.plan.new_nr(), pages=document.pages[cut:], sender=document.sender,
                           confidence="hoch", by_hand=True, note=f"abgetrennt von {document.ref}")
        self.plan.put_document(new)
        return new

    def merge(self, document_refs) -> PlanDocument:
        """the documents in the given order become the first of them; each keeps its own page order"""
        documents = [self.document(ref) for ref in document_refs]
        if len(documents) < 2 or len({d.nr for d in documents}) != len(documents):
            raise ScanError("Verbinden braucht mindestens zwei verschiedene Dokumente")
        pages = tuple(p for d in documents for p in d.pages)
        target = documents[0].changed(pages=pages, missing=(), expected=None, confidence="hoch")
        for other in documents[1:]:
            self.plan.remove_document(other.nr)
        self.plan.put_document(target)
        return target

    def move_page(self, page_ref, document_ref=None, position: int | None = None, new: bool = False) -> PlanDocument:
        """the page into a document (at 1-based position, default the end) or into a new document"""
        page = self.page(page_ref)
        if new == (document_ref is not None):
            raise ScanError("Seite verschieben: entweder ein Ziel-Dokument oder --neu")
        target = None if new else self.document(document_ref)
        self._take_out(page.hash)
        self._clear_kind(page.hash)
        if new:
            document = PlanDocument(nr=self.plan.new_nr(), pages=(page.hash,), confidence="hoch", by_hand=True)
            self.plan.put_document(document)
            return document
        target = self.plan.document(target.nr)          # may have changed when the page came from it
        pages = list(target.pages)
        if position is None:
            position = len(pages) + 1
        if not 1 <= position <= len(pages) + 1:
            raise ScanError(f"Position {position} gibt es in {target.ref} nicht (1 bis {len(pages) + 1})")
        pages.insert(position - 1, page.hash)
        document = target.changed(pages=tuple(pages))
        self.plan.put_document(document)
        return document

    def mark(self, page_ref, kind: str) -> PageDisposition:
        """leer | sichtschutz | inhalt | unklar by hand; an empty page leaves its document"""
        if kind not in ("leer", "sichtschutz", "inhalt", "unklar"):
            raise ScanError(f"Seite markieren: {kind!r} unbekannt (leer, sichtschutz, inhalt, unklar)")
        page = self.page(page_ref)
        if kind != "inhalt":
            self._take_out(page.hash)
        old = self.plan.disposition(page.hash)
        disposition = PageDisposition(page=page.hash, kind=kind, rotation=old.rotation if old else None,
                                      by_hand=True, reason="von Hand")
        self.plan.put_disposition(disposition)
        return disposition

    def rotate(self, page_ref, degrees: int) -> PageDisposition:
        if degrees not in self.ROTATIONS:
            raise ScanError(f"Drehung {degrees} ungültig (0, 90, 180 oder 270 Grad im Uhrzeigersinn)")
        page = self.page(page_ref)
        old = self.plan.disposition(page.hash) or PageDisposition(page=page.hash)
        disposition = replace(old, rotation=degrees, by_hand=True)
        self.plan.put_disposition(disposition)
        for document in self.plan.documents_of(page.hash):
            self.plan.put_document(document.changed())
        return disposition

    def label_separator(self, page_ref, code: str, text: str = "") -> PlanSeparator:
        page = self.page(page_ref)
        if not code.strip():
            raise ScanError("Trenner: das Kürzel fehlt")
        if self.plan.documents_of(page.hash):
            raise ScanError(f"Seite {page.ref} steht in einem Dokument; erst 'scan seite {page.ref} --leer' o. ä.")
        separator = PlanSeparator(page=page.hash, code=code.strip(), text=text.strip(), by_hand=True)
        self.plan.put_separator(separator)
        old = self.plan.disposition(page.hash)
        self.plan.put_disposition(PageDisposition(page=page.hash, kind="trenner",
                                                  rotation=old.rotation if old else None, by_hand=True,
                                                  reason="Trenner von Hand"))
        return separator

    # ---- helpers
    def _take_out(self, page_hash: str) -> None:
        for document in self.plan.documents_of(page_hash):
            pages = tuple(p for p in document.pages if p != page_hash)
            if pages:
                self.plan.put_document(document.changed(pages=pages))
            else:
                self.plan.remove_document(document.nr)

    def _clear_kind(self, page_hash: str) -> None:
        old = self.plan.disposition(page_hash)
        if old is not None and old.kind:
            self.plan.put_disposition(PageDisposition(page=page_hash, rotation=old.rotation, by_hand=old.by_hand))
