"""What is due according to the archive (design section 5, DeadlineList). Open is:
- frist set, on or after the intake day (eingang), and no tag erledigt;
- faellig set, on or after the intake day, and neither bezahlt nor erledigt;
- handlungsbedarf non-empty and no erledigt (listed on its own when there is no frist or the frist
  lies before the intake day; with a current frist it is the text of that entry).
A frist or faellig before the intake day was already history when the document was filed (old
paperwork taken into the archive later): its entry is closed (before_intake), never overdue, and
shown only with include_closed. The transcription judges handlungsbedarf against the intake day, so
a reminder that arrives after its due date stays open through it.
Sorted by date (undated last), overdue marked."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ...core.money import Money
from .archived_document import ArchivedDocument
from .deadline_entry import DeadlineEntry


class DeadlineList:
    @classmethod
    def of(cls, documents: Iterable[ArchivedDocument], today: dt.date,
           include_closed: bool = False) -> list[DeadlineEntry]:
        entries = [e for d in documents for e in cls.entries(d, today) if include_closed or not e.closed]
        return sorted(entries, key=lambda e: (e.date is None, e.date or dt.date.max, e.document.path, e.kind))

    @staticmethod
    def entries(d: ArchivedDocument, today: dt.date) -> list[DeadlineEntry]:
        done = d.has_tag(ArchivedDocument.DONE_TAG)
        paid = done or d.has_tag(ArchivedDocument.PAID_TAG)
        result = []
        current_deadline = d.deadline is not None and d.deadline >= d.received_on
        if d.deadline is not None:
            text = " - ".join(t for t in (d.deadline_text, d.action if current_deadline else "") if t) or "Frist"
            result.append(DeadlineList._dated(d, "frist", d.deadline, text, done, today))
        if d.action and not current_deadline:
            result.append(DeadlineEntry(d, "handlungsbedarf", None, d.action, done, False))
        if d.due_date is not None:
            text = "zahlen" + (f": {Money.format(d.amount_cents)}" if d.amount_cents is not None else "")
            result.append(DeadlineList._dated(d, "faellig", d.due_date, text, paid, today))
        return result

    @staticmethod
    def _dated(d: ArchivedDocument, kind: str, date: dt.date, text: str, tagged_closed: bool,
               today: dt.date) -> DeadlineEntry:
        before_intake = date < d.received_on
        closed = tagged_closed or before_intake
        return DeadlineEntry(d, kind, date, text, closed, not closed and date < today, before_intake)
