"""Applies Gunnar's booking decisions (state.toml, BookingDecisions) to the database - after every
imported file and by 'papierkram booking derive', so that they hold after a rebuild from the raw files.

- merge: the bookings the rows of both sides belong to are merged into one (BookingMerger);
  nothing to do while a side's file is not imported yet (dormant) or once they are one booking.
- real / distinct: booking_acknowledgement is rebuilt as a whole from the decisions.
A merge that is refused now (e.g. manual categories that contradict each other) is reported as a
problem and left undone; the import goes on. Call inside a transaction."""
from __future__ import annotations

import dataclasses

from ..db.database import Database
from .booking_decision import BookingDecision
from .booking_decision_error import BookingDecisionError
from .booking_merger import BookingMerger
from .importer_catalog import ImporterCatalog
from .repository import BankingRepository


@dataclasses.dataclass
class ApplyResult:
    merged: int = 0
    acknowledged: int = 0
    dormant: int = 0
    problems: list[str] = dataclasses.field(default_factory=list)


class DecisionApplier:
    def __init__(self, db: Database, catalog: ImporterCatalog | None = None):
        self.db = db
        self.repo = BankingRepository(db)
        self.merger = BookingMerger(db, catalog)

    def apply(self, decisions: list[BookingDecision]) -> ApplyResult:
        result = ApplyResult()
        for d in decisions:
            if d.kind == BookingDecision.MERGE:
                self._merge(d, result)
        acknowledgements = []
        for d in decisions:
            if d.kind == BookingDecision.REAL:
                acknowledgements += self._real(d, result)
            elif d.kind == BookingDecision.DISTINCT:
                acknowledgements += self._distinct(d, result)
        self.repo.replace_acknowledgements(acknowledgements)
        result.acknowledged = len(acknowledgements)
        return result

    def _ids(self, rows: tuple[str, ...]) -> set[int]:
        return self.repo.bookings_of_rows([(r.split(":")[0], int(r.split(":")[1])) for r in rows])

    def _merge(self, d: BookingDecision, result: ApplyResult) -> None:
        first, second = self._ids(d.rows), self._ids(d.other_rows)
        if not first or not second:
            result.dormant += 1
            return
        ids = sorted(first | second)
        while len(ids) > 1:
            try:
                with self.db.transaction():   # savepoint: a refused merge leaves nothing half done
                    outcome = self.merger.merge(ids[0], ids[1])
            except BookingDecisionError as e:
                result.problems.append(f"Entscheidung 'zusammenführen' ({d.note}) nicht angewandt: {e}")
                return
            result.merged += 1
            ids = sorted((set(ids) - {outcome.removed}) | {outcome.survivor})

    def _single(self, d: BookingDecision, rows: tuple[str, ...], result: ApplyResult) -> int | None:
        ids = self._ids(rows)
        if len(ids) > 1:
            result.problems.append(f"Entscheidung '{d.kind}' ({d.note}): die Zeilen gehören zu {len(ids)} "
                                   "Buchungen - nicht angewandt")
        if len(ids) != 1:
            result.dormant += not ids
            return None
        return ids.pop()

    def _real(self, d: BookingDecision, result: ApplyResult) -> list[tuple]:
        booking = self._single(d, d.rows, result)
        if booking is None:
            return []
        return [("real", booking, None, file_id) for file_id in self.repo.import_file_ids(list(d.files)).values()]

    def _distinct(self, d: BookingDecision, result: ApplyResult) -> list[tuple]:
        first, second = self._single(d, d.rows, result), self._single(d, d.other_rows, result)
        if first is None or second is None or first == second:
            return []
        return [("distinct", min(first, second), max(first, second), None)]
