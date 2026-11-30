"""Builds the rows of 'papierkram akten list' from the contract index and the archive index (documents
of each Akte, their open deadlines)."""
from __future__ import annotations

import datetime as dt

from ..contracts.deadline_calculator import DeadlineCalculator
from ..contracts.repository import ContractRepository
from ..db.database import Database
from .akte_documents import AkteDocuments
from .akte_list_row import AkteListRow
from .legacy_backlog import LegacyBacklog


class AkteListing:
    def __init__(self, db: Database):
        self.db = db
        self.contracts = ContractRepository(db)
        self.calculator = DeadlineCalculator()

    def rows(self, today: dt.date, backlog: LegacyBacklog | None = None) -> list[AkteListRow]:
        backlog = backlog or LegacyBacklog()
        documents = AkteDocuments.by_akte(self.db)
        result = []
        for r in self.contracts.all():
            docs = AkteDocuments.of(documents, r.akte_key)
            open_ = r.status == "active"
            regular = self.calculator.next_deadline(r.term, today) if open_ else None
            dated = tuple(n for n in r.notes if n.is_deadline and n.date >= today) if open_ else ()
            result.append(AkteListRow(r, regular, dated, r.current_premium(today), len(docs),
                                      tuple(docs.open_deadlines(today)), backlog.pending_of(r.akte_key)))
        return result
