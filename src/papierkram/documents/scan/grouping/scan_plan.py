"""The scan plan (scan/stapel.json): documents, separator labels, page dispositions, the origin of the
grouping and the next document number (numbers are never reused).

Persistence: canonical JSON (UTF-8, sorted keys, indent 1, trailing newline) through AtomicWriter; reading
is strict (exact keys, known version, a page in at most one document, numbers unique and below next_nr) -
a broken plan raises ScanError instead of being repaired silently. A missing file is an empty plan."""
from __future__ import annotations

from pathlib import Path

from ..scan_error import ScanError
from ..scan_json import ScanJson
from .grouping_origin import GroupingOrigin
from .page_disposition import PageDisposition
from .plan_document import PlanDocument
from .plan_separator import PlanSeparator


class ScanPlan:
    VERSION = 1
    KEYS = ("version", "naechste_nr", "dokumente", "trenner", "seiten", "ordnung")

    def __init__(self, documents=(), separators=(), dispositions=(), origin: GroupingOrigin | None = None,
                 next_nr: int = 1):
        self.documents: list[PlanDocument] = list(documents)
        self.separators: dict[str, PlanSeparator] = {s.page: s for s in separators}
        self.dispositions: dict[str, PageDisposition] = {d.page: d for d in dispositions if not d.empty}
        self.origin = origin
        self.next_nr = max([next_nr] + [d.nr + 1 for d in self.documents])
        self.check()

    # ---- queries
    def document(self, nr: int) -> PlanDocument | None:
        return next((d for d in self.documents if d.nr == nr), None)

    def documents_of(self, page: str) -> list[PlanDocument]:
        return [d for d in self.documents if page in d.pages]

    def disposition(self, page: str) -> PageDisposition | None:
        return self.dispositions.get(page)

    def separator(self, page: str) -> PlanSeparator | None:
        return self.separators.get(page)

    def frozen_pages(self) -> set[str]:
        """pages the grouping must not offer again: in a frozen document or decided by hand"""
        pages = {p for d in self.documents if d.frozen for p in d.pages}
        pages |= {p for p, d in self.dispositions.items() if d.by_hand and d.kind and d.kind != "inhalt"}
        return pages

    # ---- changes (used by PlanEditor and Grouper)
    def new_nr(self) -> int:
        nr = self.next_nr
        self.next_nr += 1
        return nr

    def put_document(self, document: PlanDocument) -> None:
        """insert or replace by nr; an empty document is removed"""
        self.documents = [d for d in self.documents if d.nr != document.nr]
        if document.pages:
            self.documents.append(document)
            self.documents.sort(key=lambda d: d.nr)
        self.next_nr = max(self.next_nr, document.nr + 1)

    def remove_document(self, nr: int) -> None:
        self.documents = [d for d in self.documents if d.nr != nr]

    def put_disposition(self, disposition: PageDisposition) -> None:
        if disposition.empty:
            self.dispositions.pop(disposition.page, None)
        else:
            self.dispositions[disposition.page] = disposition

    def put_separator(self, separator: PlanSeparator) -> None:
        self.separators[separator.page] = separator

    # ---- invariants
    def check(self) -> None:
        seen: dict[str, int] = {}
        numbers: set[int] = set()
        for document in self.documents:
            if document.nr in numbers:
                raise ScanError(f"Stapelplan: Nummer D{document.nr} doppelt vergeben")
            if document.nr >= self.next_nr or document.nr < 1:
                raise ScanError(f"Stapelplan: D{document.nr} außerhalb der vergebenen Nummern")
            numbers.add(document.nr)
            for page in document.pages:
                if page in seen:
                    raise ScanError(f"Stapelplan: Seite {page[:12]} steht in D{seen[page]} und D{document.nr}")
                seen[page] = document.nr

    # ---- persistence
    def to_dict(self) -> dict:
        return {"version": self.VERSION, "naechste_nr": self.next_nr,
                "dokumente": [d.to_dict() for d in sorted(self.documents, key=lambda d: d.nr)],
                "trenner": [s.to_dict() for _, s in sorted(self.separators.items())],
                "seiten": [d.to_dict() for _, d in sorted(self.dispositions.items())],
                "ordnung": self.origin.to_dict() if self.origin else None}

    def to_json(self) -> str:
        return ScanJson.text(self.to_dict())

    @classmethod
    def from_dict(cls, data: dict) -> "ScanPlan":
        if not isinstance(data, dict) or set(data) != set(cls.KEYS):
            raise ScanError(f"stapel.json: Felder {sorted(data) if isinstance(data, dict) else data!r}, "
                            f"erwartet {sorted(cls.KEYS)}")
        if data["version"] != cls.VERSION:
            raise ScanError(f"stapel.json: Version {data['version']!r} unbekannt (erwartet {cls.VERSION})")
        plan = cls(documents=[PlanDocument.from_dict(d) for d in data["dokumente"]],
                   separators=[PlanSeparator.from_dict(s) for s in data["trenner"]],
                   dispositions=[PageDisposition.from_dict(s) for s in data["seiten"]],
                   origin=GroupingOrigin.from_dict(data["ordnung"]) if data["ordnung"] is not None else None)
        if int(data["naechste_nr"]) < plan.next_nr:
            raise ScanError(f"stapel.json: naechste_nr {data['naechste_nr']} kleiner als eine vergebene Nummer")
        plan.next_nr = int(data["naechste_nr"])
        return plan

    @classmethod
    def load(cls, path: Path) -> "ScanPlan":
        path = Path(path)
        if not path.exists():
            return cls()
        return cls.from_dict(ScanJson.read(path))

    def save(self, path: Path) -> None:
        self.check()
        ScanJson.write(path, self.to_dict())
