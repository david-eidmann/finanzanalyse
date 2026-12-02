"""The scan note of an archived document (sidecar key scan_hinweis): what Gunnar should know about how it was
cut out of the scanner feeds - pages missing as the grouping found them, an uncertain grouping, pages whose
reading is in doubt (PageVerdict.doubt: the two readings disagree / maybe empty; legibility not 'gut'), pages decided
by hand, pages whose disputed numbers a tie-break settled ('per Drittlesung geklärt' - not 'unsicher' for its
legibility alone). "" when there is nothing to say. PREFIXES: the beginnings of the parts this class writes (a
rewrite of a filed document replaces exactly those and keeps any other part, FiledHeaderUpdate)."""
from __future__ import annotations

from ..ai.page_verdict import PageVerdict
from ..grouping.plan_document import PlanDocument
from .planned_pages import PlannedPages


class ScanNote:
    PREFIXES = ("fehlende Seiten laut Gruppierung", "erwartet ", "Gruppierung unsicher", "Lesung unsicher auf Seite",
                "per Drittlesung geklärt", "Dokument von Hand geordnet", "von Hand entschieden")

    @classmethod
    def of(cls, doc: PlanDocument, pages: PlannedPages) -> str:
        parts = []
        if doc.missing:
            parts.append("fehlende Seiten laut Gruppierung: " + ", ".join(doc.missing))
        elif doc.expected and doc.expected > len(pages):
            parts.append(f"erwartet {doc.expected} Seiten, abgelegt {len(pages)}")
        if doc.confidence == "niedrig":
            parts.append("Gruppierung unsicher" + (f" ({doc.note})" if doc.note else ""))
        doubt = [f"{n} ({s.ref})" for n, (s, r) in enumerate(zip(pages.statuses, pages.records), 1)
                 if cls.doubtful(r)]
        if doubt:
            parts.append("Lesung unsicher auf Seite " + ", ".join(doubt))
        settled = [f"{n} ({s.ref})" for n, (s, r) in enumerate(zip(pages.statuses, pages.records), 1)
                   if PageVerdict.settled(r)]
        if settled:
            parts.append("per Drittlesung geklärt: Seite " + ", ".join(settled))
        hand = [f"{n} ({s.ref})" for n, s in enumerate(pages.statuses, 1) if s.source == "hand"]
        if doc.by_hand:
            parts.append("Dokument von Hand geordnet")
        elif hand:
            parts.append("von Hand entschieden: Seite " + ", ".join(hand))
        return "; ".join(parts)

    @staticmethod
    def doubtful(record) -> bool:
        """the readings disagree or the page may be empty (PageVerdict.doubt), the reader's legibility is not
        'gut' (unless a tie-break settled the page), or no reading at all"""
        reading = PageVerdict.reading(record)
        if reading is None or PageVerdict.doubt(record):
            return True
        return reading.answer.get("lesbarkeit") not in (None, "gut") and not PageVerdict.settled(record)
