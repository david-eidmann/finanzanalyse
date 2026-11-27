"""Builds the rows of 'finanz akten list' from the index (contracts + documents)."""
from __future__ import annotations

import datetime as dt

from ..contracts.deadline_calculator import DeadlineCalculator
from ..contracts.repository import ContractRepository
from ..db.database import Database
from .akte_list_row import AkteListRow
from .repository import DocumentRepository


class AkteListing:
    def __init__(self, db: Database):
        self.contracts = ContractRepository(db)
        self.documents = DocumentRepository(db)
        self.calculator = DeadlineCalculator()

    def rows(self, today: dt.date) -> list[AkteListRow]:
        counts = {k: len(v) for k, v in self.documents.by_akte().items()}
        result = []
        for r in self.contracts.all():
            open_ = r.status == "active"
            regular = self.calculator.next_deadline(r.term, today) if open_ else None
            dated = tuple(n for n in r.notes if n.is_deadline and n.date >= today) if open_ else ()
            result.append(AkteListRow(r, regular, dated, r.current_premium(today), counts.get(r.akte_key, 0)))
        return result

    def unsorted_count(self) -> int:
        return len(self.documents.by_akte().get(None, []))
