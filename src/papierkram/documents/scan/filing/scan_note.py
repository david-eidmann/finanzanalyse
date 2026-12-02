"""The scan note of an archived document (sidecar key scan_hinweis): what Gunnar should know about how it was
cut out of the scanner feeds - pages missing as the grouping found them, an uncertain grouping, pages whose
reading is in doubt (the readings disagree, legibility not 'gut', the reader's own doubt flag), pages decided
by hand. "" when there is nothing to say."""
from __future__ import annotations

from ..ai.reading_comparison import ReadingComparison
from ..grouping.plan_document import PlanDocument
from .planned_pages import PlannedPages


class ScanNote:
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
        hand = [f"{n} ({s.ref})" for n, s in enumerate(pages.statuses, 1) if s.source == "hand"]
        if doc.by_hand:
            parts.append("Dokument von Hand geordnet")
        elif hand:
            parts.append("von Hand entschieden: Seite " + ", ".join(hand))
        return "; ".join(parts)

    @staticmethod
    def doubtful(record) -> bool:
        reading = record.reading
        if reading is None:
            return True
        answer = reading.answer
        if answer.get("zweifel") or getattr(reading, "doubt", False):
            return True
        if answer.get("lesbarkeit") not in (None, "gut"):
            return True
        first = next((r for r in record.readings if r.role == "lesen"), None)
        second = next((r for r in reversed(record.readings) if r.role == "klaeren"), None)
        return bool(first is not None and second is not None and ReadingComparison(first, second).flags())
