"""Gunnar's stored marks on the review page (the way back from 'scan anmerkungen'): at each page and document
the marks read so far - open ones in colour, done ones pale with the step that was run, discarded ones struck
through - and the data the marking script needs (the mark buttons from AnnotationMarks, the store's identity,
the identities already read, so a mark still in the browser's storage is not counted twice).

A page mark shows at its place (reference and hash; else the first place of the hash). A document note shows at
the document that holds its first page now; if that page is in no document any more, at the page."""
from __future__ import annotations

import html
import json

from ..annotations.annotation import Annotation
from ..annotations.annotation_marks import AnnotationMarks
from ..annotations.annotation_store import AnnotationStore


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


class ReviewAnnotations:
    STATE_TEXT = {"offen": "offen", "umgesetzt": "umgesetzt", "verworfen": "verworfen"}

    def __init__(self, store: AnnotationStore, plan, places, stack_id: str):
        self.store = store
        self.stack_id = stack_id
        refs = {p.ref: p.record.hash for p in places}
        first = {}
        for p in places:
            first.setdefault(p.record.hash, p.ref)
        self.at_page: dict[str, list[Annotation]] = {}        # ref -> marks
        self.at_document: dict[int, list[Annotation]] = {}    # nr -> notes
        for a in store.annotations:
            docs = plan.documents_of(a.page) if a.target == "dokument" else []
            if docs:
                self.at_document.setdefault(docs[0].nr, []).append(a)
                continue
            ref = a.ref if refs.get(a.ref) == a.page else first.get(a.page)
            if ref is not None:
                self.at_page.setdefault(ref, []).append(a)

    @classmethod
    def empty(cls) -> "ReviewAnnotations":
        return cls(AnnotationStore(), None, [], "")

    def page(self, ref: str) -> str:
        return self._badges(self.at_page.get(ref, []))

    def document(self, nr: int) -> str:
        return self._badges(self.at_document.get(nr, []))

    def marked_page(self, ref: str) -> bool:
        return ref in self.at_page

    def marked_document(self, nr: int) -> bool:
        return nr in self.at_document

    def _badges(self, annotations: list[Annotation]) -> str:
        if not annotations:
            return ""
        parts = []
        for a in annotations:
            what = a.what()
            if a.state == "umgesetzt" and a.step:
                what += f" ✓ {a.step}"
            elif a.state == "verworfen":
                what += " (verworfen" + (f": {a.note}" if a.note else "") + ")"
            if a.note and a.state == "umgesetzt":
                what += f" ({a.note})"
            title = f"{a.id} {self.STATE_TEXT[a.state]} - eingelesen {a.read_at} aus {a.source}"
            parts.append(f'<span class="an an-{esc(a.state)}" title="{esc(title)}"><b>{esc(a.id)}</b> {esc(what)}</span>')
        return '<div class="anm">' + "".join(parts) + "</div>"

    def data(self) -> str:
        """the JSON for the marking script, safe inside <script type="application/json">"""
        total = len(self.store.annotations)
        data = {"stapel": self.stack_id, "marken": AnnotationMarks.to_page(),
                "bekannt": sorted(self.store.identities()), "eingelesen": total, "offen": len(self.store.open())}
        return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
