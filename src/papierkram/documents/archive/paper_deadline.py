"""The deadline state of one paper for a list row and the state filter of a paged list - decided by
DeadlineList.entries (the paper's entries: per kind the earliest open one of any of its files), never
by rules of its own:

- state: the worst state of the paper - 'ueberfaellig' (an entry is overdue), 'offen' (an entry is
  open, none overdue), 'erledigt' (entries, none open, one ticked off), 'bei_eingang_verstrichen'
  (entries, none open, none ticked off: all lapsed at intake), None (no entries);
- next_date: the earliest date of the open entries (None: no open dated entry);
- matches(wanted): the state filter - 'offen' = any entry open (overdue ones included, as in
  DeadlineList), 'ueberfaellig' = an entry overdue, 'erledigt' = state erledigt."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ..documents_error import DocumentsError
from .archived_document import ArchivedDocument
from .deadline_list import DeadlineList


@dataclass(frozen=True)
class PaperDeadline:
    OVERDUE, OPEN, DONE, LAPSED = "ueberfaellig", "offen", "erledigt", "bei_eingang_verstrichen"
    FILTERS = (OPEN, OVERDUE, DONE)

    state: str | None
    next_date: dt.date | None

    @classmethod
    def of(cls, paper: ArchivedDocument, today: dt.date) -> "PaperDeadline":
        entries = DeadlineList.entries(paper, today)
        open_ = [e for e in entries if not e.closed]
        if any(e.overdue for e in open_):
            state = cls.OVERDUE
        elif open_:
            state = cls.OPEN
        elif any(e.done for e in entries):
            state = cls.DONE
        elif entries:
            state = cls.LAPSED
        else:
            state = None
        dates = [e.date for e in open_ if e.date is not None]
        return cls(state, min(dates) if dates else None)

    @classmethod
    def check(cls, wanted: str) -> str:
        if wanted not in cls.FILTERS:
            raise DocumentsError(f"Status {wanted!r} unbekannt (erlaubt: {', '.join(cls.FILTERS)})")
        return wanted

    def matches(self, wanted: str) -> bool:
        if wanted == self.OPEN:
            return self.state in (self.OPEN, self.OVERDUE)
        return self.state == self.check(wanted)
