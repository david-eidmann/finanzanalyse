"""What is due according to the archive (design section 5, DeadlineList). Open is:
- frist set, not lapsed (below), and no tag erledigt;
- faellig set, not lapsed, and neither bezahlt nor erledigt;
- handlungsbedarf non-empty and no erledigt (listed on its own when there is no frist or the frist
  is lapsed; with an open frist it is the text of that entry).
A frist or faellig before the intake day (eingang) stays open - shown as overdue - as long as it lies
at most INTAKE_GRACE_DAYS before the intake day: an overdue reminder or invoice that arrives late is
the most urgent case and must not vanish. Older dates were history when the document was filed (old
paperwork taken in later): the entry is 'bei Eingang verstrichen' - not open, never overdue, never
'erledigt' (only Gunnar ticks that off); listed with include_closed (fristen --alle) and named in
the intake report.
Sorted by date (undated last), overdue marked."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ...core.money import Money
from .archived_document import ArchivedDocument
from .deadline_entry import DeadlineEntry


class DeadlineList:
    INTAKE_GRACE_DAYS = 90      # a date up to this many days before eingang is still open (overdue)

    @classmethod
    def of(cls, documents: Iterable[ArchivedDocument], today: dt.date,
           include_closed: bool = False) -> list[DeadlineEntry]:
        entries = [e for d in documents for e in cls.entries(d, today) if include_closed or not e.closed]
        return sorted(entries, key=lambda e: (e.date is None, e.date or dt.date.max, e.document.path, e.kind))

    @classmethod
    def for_intake(cls, documents: Iterable[ArchivedDocument], today: dt.date) -> list[DeadlineEntry]:
        """what the intake report names for the documents it stored: the open entries and those
        that had lapsed before the intake (so Gunnar sees them once)"""
        return [e for e in cls.of(documents, today, include_closed=True) if not e.done]

    @classmethod
    def lapsed(cls, date: dt.date, received_on: dt.date) -> bool:
        return date < received_on - dt.timedelta(days=cls.INTAKE_GRACE_DAYS)

    @classmethod
    def entries(cls, d: ArchivedDocument, today: dt.date) -> list[DeadlineEntry]:
        done = d.has_tag(ArchivedDocument.DONE_TAG)
        paid = done or d.has_tag(ArchivedDocument.PAID_TAG)
        result = []
        current_deadline = d.deadline is not None and not cls.lapsed(d.deadline, d.received_on)
        if d.deadline is not None:
            text = " - ".join(t for t in (d.deadline_text, d.action if current_deadline else "") if t) or "Frist"
            result.append(cls._dated(d, "frist", d.deadline, text, done, today))
        if d.action and not current_deadline:
            result.append(DeadlineEntry(d, "handlungsbedarf", None, d.action, done, False))
        if d.due_date is not None:
            text = "zahlen" + (f": {Money.format(d.amount_cents)}" if d.amount_cents is not None else "")
            result.append(cls._dated(d, "faellig", d.due_date, text, paid, today))
        return result

    @classmethod
    def _dated(cls, d: ArchivedDocument, kind: str, date: dt.date, text: str, done: bool,
               today: dt.date) -> DeadlineEntry:
        lapsed = not done and cls.lapsed(date, d.received_on)
        return DeadlineEntry(d, kind, date, text, done, not done and not lapsed and date < today, lapsed)
