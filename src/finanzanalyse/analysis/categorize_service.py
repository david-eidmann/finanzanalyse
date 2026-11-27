"""One categorisation run: read regeln/, sync the index, resolve the counterparty of every booking,
apply the rules and store the rule assignments - all database writes in one transaction.

After run() the rule set (with ids), the resolver and the categorizer are attributes, so other classes
(report, findings) reuse them instead of computing them again."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from ..db.database import Database
from .assignment import Assignment
from .booking import Booking
from .categorize_result import CategorizeResult, UnclearCounterparty
from .categorizer import Categorizer
from .category_store import CategoryStore
from .counterparty_resolver import CounterpartyResolver
from .ledger import Ledger
from .rule import Rule
from .rule_files import RuleFiles
from .rule_set import RuleSet
from .rules_root import RulesRoot


class CategorizeService:
    TOP_UNCLEAR = 15

    def __init__(self, db: Database, rules_root: RulesRoot):
        self.db = db
        self.rules_root = rules_root
        self.store = CategoryStore(db)
        self.rule_set: RuleSet | None = None
        self.resolver: CounterpartyResolver | None = None
        self.categorizer: Categorizer | None = None
        self.bookings: list[Booking] = []

    def run(self) -> CategorizeResult:
        rule_set = RuleFiles(self.rules_root).load()
        bookings = Ledger(self.db).bookings()
        resolver = CounterpartyResolver(bookings)
        with self.db.transaction():
            rule_set = self.store.sync(rule_set)
            categorizer = Categorizer(rule_set)
            matches = {b.id: categorizer.match(b, resolver.resolve(b)) for b in bookings}
            writes = self.store.replace_rule_assignments(matches)
        self.rule_set, self.resolver, self.categorizer, self.bookings = rule_set, resolver, categorizer, bookings
        return self._result(matches, writes)

    def assignments(self, bookings: Iterable[Booking] | None = None) -> dict[int, Assignment]:
        """booking id -> Assignment for EVERY given booking (default: all); without a row the
        'unklar' category with assigned_by 'none'. Runs the categorisation first if not done yet."""
        if self.rule_set is None:
            self.run()
        stored = self.store.assignments()
        unclear = self.rule_set.unclear
        return {b.id: stored.get(b.id) or Assignment(b.id, unclear, "none")
                for b in (self.bookings if bookings is None else bookings)}

    def _result(self, matches: dict[int, Rule | None], writes: int) -> CategorizeResult:
        by_rule = {r.name: 0 for r in self.rule_set.rules}
        for rule in matches.values():
            if rule is not None:
                by_rule[rule.name] += 1
        assignments = self.assignments()
        unclear_counterparties: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        unclear = unclear_volume = total_volume = 0
        for b in self.bookings:
            is_unclear = assignments[b.id].category.is_unclear
            unclear += is_unclear
            if b.is_own_transfer:
                continue
            total_volume += abs(b.amount_cents)
            if is_unclear:
                unclear_volume += abs(b.amount_cents)
                entry = unclear_counterparties[self.resolver.resolve(b).name]
                entry[0] += 1
                entry[1] += abs(b.amount_cents)
        top = sorted(unclear_counterparties.items(), key=lambda item: (-item[1][1], item[0]))[:self.TOP_UNCLEAR]
        return CategorizeResult(
            bookings=len(self.bookings), by_rule=by_rule,
            manual=sum(a.assigned_by == "manual" for a in assignments.values()),
            unclear=unclear, unclear_volume_cents=unclear_volume, total_volume_cents=total_volume,
            rule_writes=writes,
            unclear_counterparties=[UnclearCounterparty(name, n, cents) for name, (n, cents) in top])
