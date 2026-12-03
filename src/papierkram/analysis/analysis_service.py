"""The analysis pipeline: refresh() writes what is derived (rule categories, automatic Akte links),
run() builds an AnalysisRun from the database state without writing anything."""
from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Iterable, Mapping, Sequence

from ..contracts.akte_record import AkteRecord
from ..contracts.repository import ContractRepository
from ..db.database import Database
from .account_coverage import AccountCoverage
from .analysis_run import AnalysisRun
from .assignment import Assignment
from .booking import Booking
from .categorize_result import CategorizeResult
from .categorize_service import CategorizeService
from .category import Category
from .category_store import CategoryStore
from .contract_link_store import ContractLinkStore
from .contract_matcher import ContractMatcher
from .counterparty import Counterparty
from .counterparty_resolver import CounterpartyResolver
from .ledger import Ledger
from .recurring_detector import RecurringDetector
from .recurring_series import RecurringSeries
from .rules_root import RulesRoot

log = logging.getLogger("papierkram.analysis.service")


class AnalysisService:
    FALLBACK_UNCLEAR = Category("Unklar", "neutral", "unklar")

    def __init__(self, db: Database, today: dt.date | None = None):
        self.db = db
        self.today = today or dt.date.today()
        self.links_inserted = self.links_deleted = 0
        self._bookings: list[Booking] | None = None
        self._resolver: CounterpartyResolver | None = None

    def refresh(self, rules_root: RulesRoot) -> CategorizeResult:
        """categorise every booking (CategorizeService.run) and store the automatic Akte links"""
        service = CategorizeService(self.db, rules_root)
        result = service.run()
        self._bookings, self._resolver = service.bookings, service.resolver
        entries = [(b, self._resolver.resolve(b)) for b in self._bookings]
        matches = ContractMatcher(ContractRepository(self.db).all(), (cp for _, cp in entries)).matches(entries)
        self.links_inserted, self.links_deleted = ContractLinkStore(self.db).store(matches)
        log.info("Akte links: %d matched, %d inserted, %d deleted", len(matches), self.links_inserted,
                 self.links_deleted)
        return result

    def run(self, akten: Sequence[AkteRecord] | None = None) -> AnalysisRun:
        """the analysis of the current database state; with akten, bookings without a stored link are
        also matched in memory (a rejected link stays rejected) - for readers that must not write"""
        ledger = Ledger(self.db)
        bookings = self._bookings if self._bookings is not None else ledger.bookings()
        resolver = self._resolver or CounterpartyResolver(bookings)
        counterparties = {b.id: resolver.resolve(b) for b in bookings}
        store = CategoryStore(self.db)
        stored = store.assignments()
        unclear = store.unclear_category() or self.FALLBACK_UNCLEAR
        assignments = {b.id: stored.get(b.id) or Assignment(b.id, unclear, "none") for b in bookings}
        links_store = ContractLinkStore(self.db)
        links = links_store.links()
        if akten is not None:
            known = links_store.known()
            for booking_id, akte_key in ContractMatcher(akten, counterparties.values()).matches(
                    (b, counterparties[b.id]) for b in bookings if b.id not in links).items():
                if (booking_id, akte_key) not in known:
                    links[booking_id] = akte_key
        coverage = tuple(ledger.coverage())
        return AnalysisRun(today=self.today, bookings=tuple(bookings), coverage=coverage,
                           counterparties=counterparties, assignments=assignments,
                           series=self.detect_series(bookings, counterparties, coverage), akte_links=links,
                           loan_instalments=tuple(ledger.loan_instalments()))

    @staticmethod
    def detect_series(bookings: Iterable[Booking], counterparties: Mapping[int, Counterparty],
                      coverage: Iterable[AccountCoverage]) -> tuple[RecurringSeries, ...]:
        """RecurringDetector over all bookings, horizon, start and closing day per account from its coverage"""
        coverage = list(coverage)
        horizon = {c.account_id: c.end for c in coverage if c.end}
        start = {c.account_id: c.start for c in coverage if c.start}
        closed = {c.account_id: c.closed_on for c in coverage if c.closed_on}
        entries = [(b, counterparties[b.id]) for b in bookings if b.account_id in horizon]
        return tuple(RecurringDetector(horizon, start, closed).detect(entries))
