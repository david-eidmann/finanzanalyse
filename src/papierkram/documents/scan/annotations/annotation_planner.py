"""Turns the open mechanical marks into the plan editor's operations - the same PlanEditor calls the commands
'scan seite|trennen|verbinden|trenner' make, nothing rebuilt here - and runs them on the plan it is given:
a copy for the preview ('plan', 'anwenden' without --ja), the real plan for 'anwenden --ja' (PlanFix saves it).

Order and references: page references ('12.3') and document numbers never shift in this store (pages are kept
by hash, numbers are never reused), so the steps run in scan order of their pages, per page in ORDER; each step
is resolved against the plan as the steps before left it (e.g. 'zum_vorigen' on the first page of D13 joins it
to the document before it *now*). What the plan already says is 'nichts zu tun'. Marks of one page that
contradict each other (AnnotationMarks.conflict, or the same mark with two values) are conflicts: none of them
runs, nothing is guessed.

    leer         -> scan seite R --leer
    inhalt       -> scan seite R --inhalt                     (only if the page is in no document)
    drehen N     -> scan seite R --drehen N
    trenner K T  -> scan trenner R K "T"
    neu          -> scan trennen D R      (R inside D)        | scan seite R --neu (R in no document)
    zum_vorigen  -> scan verbinden C D    (R first page of D) | scan seite R --nach C (otherwise);
                    C = the document of the nearest page before R in scan order"""
from __future__ import annotations

from ..grouping.page_view import PageView
from ..grouping.plan_editor import PlanEditor
from ..grouping.scan_plan import ScanPlan
from ..scan_error import ScanError
from .annotation import Annotation
from .annotation_marks import AnnotationMarks
from .annotation_plan import AnnotationPlan
from .annotation_step import AnnotationStep

CMD = "papierkram scan"


class AnnotationPlanner:
    ORDER = ("inhalt", "leer", "trenner", "drehen", "zum_vorigen", "neu")

    def __init__(self, places, plan: ScanPlan):
        self.views = places if places and isinstance(places[0], PageView) else PageView.all(places)
        self.plan = plan
        self.editor = PlanEditor(plan, self.views)
        self.by_ref = {v.ref: v for v in self.views}
        self.first = {}
        for v in self.views:
            self.first.setdefault(v.hash, v)

    def run(self, annotations: list[Annotation]) -> AnnotationPlan:
        result = AnnotationPlan()
        groups: dict[str, list[Annotation]] = {}
        for a in annotations:
            if not a.is_open:
                continue
            if a.target == "seite" and (AnnotationMarks.mechanical(a.mark) or a.mark == AnnotationMarks.CHECKED):
                groups.setdefault(a.page, []).append(a)
            else:
                result.for_agent.append(a)
        work = []
        for page, group in groups.items():
            try:
                view = self._view(group[0])
            except ScanError as e:
                result.steps += [AnnotationStep((a.id,), a.mark, a.ref, "geht_nicht", str(e)) for a in group]
                continue
            usable = self._without_conflicts(group, view, result)
            for mark, items in usable.items():
                if mark == AnnotationMarks.CHECKED:
                    result.checked += items
                else:
                    work.append((view.position, self.ORDER.index(mark), mark, items))
        for _, _, mark, items in sorted(work, key=lambda w: (w[0], w[1])):
            result.steps.append(self._step(mark, items))
        return result

    # ---- conflicts
    def _without_conflicts(self, group, view, result) -> dict[str, list[Annotation]]:
        by_mark: dict[str, list[Annotation]] = {}
        for a in group:
            by_mark.setdefault(a.mark, []).append(a)
        bad: set[str] = set()
        for mark, items in by_mark.items():
            if len({(a.value, a.text) for a in items}) > 1:
                bad.add(mark)
                values = " / ".join(sorted({(a.value + (f' "{a.text}"' if a.text else "")) for a in items}))
                result.conflicts.append({"kennungen": [a.id for a in items], "seite": view.ref,
                                         "grund": f"{AnnotationMarks.label(mark)} zweimal verschieden: {values}"})
        names = sorted(by_mark)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if AnnotationMarks.conflict(a, b):
                    bad |= {a, b}
                    result.conflicts.append({"kennungen": [x.id for x in by_mark[a] + by_mark[b]], "seite": view.ref,
                                             "grund": f"'{AnnotationMarks.label(a)}' und '{AnnotationMarks.label(b)}' "
                                                      "widersprechen sich"})
        return {m: items for m, items in by_mark.items() if m not in bad}

    # ---- one step
    def _step(self, mark: str, items: list[Annotation]) -> AnnotationStep:
        view = self._view(items[0])
        ids = tuple(a.id for a in items)
        try:
            outcome, text, documents = self._do(mark, items[0], view)
        except ScanError as e:
            return AnnotationStep(ids, mark, view.ref, "geht_nicht", str(e))
        return AnnotationStep(ids, mark, view.ref, outcome, text, tuple(documents))

    def _do(self, mark: str, a: Annotation, view: PageView):
        ref, page = view.ref, view.hash
        docs = self.plan.documents_of(page)
        doc = docs[0] if docs else None
        old = self.plan.disposition(page)
        if mark == "leer":
            if doc is None and old is not None and old.by_hand and old.kind == "leer":
                return "nichts", "schon von Hand leer", []
            self.editor.mark(ref, "leer")
            return "schritt", f"{CMD} seite {ref} --leer", [d.nr for d in docs]
        if mark == "inhalt":
            if doc is not None:
                return "nichts", f"steht in {doc.ref}", []
            self.editor.mark(ref, "inhalt")
            return "schritt", f"{CMD} seite {ref} --inhalt", []
        if mark == "drehen":
            degrees = int(a.value)
            if old is not None and old.rotation == degrees:
                return "nichts", f"schon {degrees}° gedreht", []
            self.editor.rotate(ref, degrees)
            return "schritt", f"{CMD} seite {ref} --drehen {degrees}", [d.nr for d in docs]
        if mark == AnnotationMarks.SEPARATOR:
            slip = self.plan.separator(page)
            if slip is not None and slip.by_hand and (slip.code, slip.text) == (a.value, a.text):
                return "nichts", f"Trennblatt heißt schon {a.value}", []
            self.editor.label_separator(ref, a.value, a.text)
            return "schritt", f"{CMD} trenner {ref} {a.value}" + (f' "{a.text}"' if a.text else ""), []
        if mark == "neu":
            if doc is None:
                new = self.editor.move_page(ref, new=True)
                return "schritt", f"{CMD} seite {ref} --neu", [new.nr]
            if doc.pages[0] == page:
                return "nichts", f"beginnt schon {doc.ref}", []
            new = self.editor.split(doc.ref, ref)
            return "schritt", f"{CMD} trennen {doc.ref} {ref}", [doc.nr, new.nr]
        if mark == "zum_vorigen":
            before = self._document_before(view)
            if before is None:
                raise ScanError(f"vor Seite {ref} steht kein Dokument")
            if doc is not None and doc.nr == before.nr:
                return "nichts", f"steht schon in {doc.ref}", []
            if doc is not None and doc.pages[0] == page:
                merged = self.editor.merge([before.ref, doc.ref])
                return "schritt", f"{CMD} verbinden {before.ref} {doc.ref}", [merged.nr]
            moved = self.editor.move_page(ref, before.ref)
            return "schritt", f"{CMD} seite {ref} --nach {before.ref}", [d.nr for d in docs] + [moved.nr]
        raise ScanError(f"Marke {mark!r} hat keinen Schritt")

    # ---- helpers
    def _view(self, a: Annotation) -> PageView:
        view = self.by_ref.get(a.ref)
        if view is None or view.hash != a.page:
            view = self.first.get(a.page)
        if view is None:
            raise ScanError(f"Anmerkung {a.id}: Seite {a.ref or a.page[:12]} ist nicht im Seitenspeicher")
        return view

    def _document_before(self, view: PageView):
        for other in reversed(self.views[:view.position]):
            if other.hash == view.hash or self.first[other.hash] is not other:
                continue                # a later place of the same bytes is a duplicate, not its document
            docs = self.plan.documents_of(other.hash)
            if docs:
                return docs[0]
        return None
