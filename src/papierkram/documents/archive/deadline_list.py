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
Sorted by date (undated last), overdue marked.

Versions (a link is a pointer only, docs/archiv.md): each file keeps its own frist, faellig,
handlungsbedarf and its own erledigt/bezahlt - a tick on one file never closes another file's entry.
A paper is listed once, through its main document (a valid version on its own gives no entries):
per kind the entries of all its files are computed, and the paper shows the open one with the
earliest date (it names the file that carries it - that file is the one to tick off); with none open,
the main's closed entry (else the first version's). The paper is open while any file is open.
for_intake lists what each stored file itself carries."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ...core.money import Money
from .archived_document import ArchivedDocument
from .deadline_entry import DeadlineEntry


class DeadlineList:
    INTAKE_GRACE_DAYS = 90      # a date up to this many days before eingang is still open (overdue)
    KINDS = ("frist", "handlungsbedarf", "faellig")

    @classmethod
    def of(cls, documents: Iterable[ArchivedDocument], today: dt.date,
           include_closed: bool = False) -> list[DeadlineEntry]:
        entries = [e for d in documents for e in cls.entries(d, today) if include_closed or not e.closed]
        return sorted(entries, key=cls._order)

    @classmethod
    def for_intake(cls, documents: Iterable[ArchivedDocument], today: dt.date) -> list[DeadlineEntry]:
        """what the intake report names for the documents it stored: their own open entries and those
        that had lapsed before the intake (so Gunnar sees them once) - a stored version too"""
        entries = [e for d in documents for e in cls.own_entries(d, today) if not e.done]
        return sorted(entries, key=cls._order)

    @staticmethod
    def _order(e: DeadlineEntry) -> tuple:
        return e.date is None, e.date or dt.date.max, e.document.path, e.kind

    @classmethod
    def lapsed(cls, date: dt.date, received_on: dt.date) -> bool:
        return date < received_on - dt.timedelta(days=cls.INTAKE_GRACE_DAYS)

    @classmethod
    def entries(cls, d: ArchivedDocument, today: dt.date) -> list[DeadlineEntry]:
        """the entries of the paper d stands for (see above); [] for a valid version"""
        if d.is_version:
            return []
        if not d.version_files:
            return cls.own_entries(d, today)
        result = []
        for kind in cls.KINDS:
            of_kind = [e for m in d.members for e in cls.own_entries(m, today) if e.kind == kind]
            open_ = [e for e in of_kind if not e.closed]
            if open_:
                result.append(min(open_, key=lambda e: (e.date is None, e.date or dt.date.max)))
            elif of_kind:
                result.append(of_kind[0])
        return result

    @classmethod
    def own_entries(cls, d: ArchivedDocument, today: dt.date) -> list[DeadlineEntry]:
        """the entries of this one file, with its own state tags"""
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
