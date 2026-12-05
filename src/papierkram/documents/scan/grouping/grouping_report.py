"""What one grouping run did: per window (and clarification) the pages, whether the answer came from the
cache, tokens, cost, seconds and failures; totals for 'scan lauf'. A call paid in this run that went out
pseudonymised carries `pseudonymisiert` (replacements; None otherwise) and `hinweise` (kinds of protected terms
its answer named that it never sent - a notice, never the term).

Batch (GroupingCall with a gate): batch_queued - calls queued for the next submit, batch_queued_usd their
estimate at the batch price (what GroupingStage submits and the budget counts); batch_waiting - calls whose
request sits in an open batch. Neither is a call of `calls` (nothing was answered)."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from ...pseudonym.pseudonym_session import PseudonymSession


@dataclass
class GroupingReport:
    calls: list[dict] = field(default_factory=list)     # one entry per window / clarification
    frozen_documents: int = 0
    settled_pages: int = 0      # 'unklar'/'dublette' kept unasked: nothing new in their pile (Grouper)
    batch_queued: int = 0
    batch_queued_usd: Decimal = Decimal(0)
    batch_waiting: int = 0

    def add(self, **entry) -> None:
        self.calls.append(entry)

    @property
    def paid_calls(self) -> int:
        return sum(1 for c in self.calls if not c["cached"])

    @property
    def cache_hits(self) -> int:
        return sum(1 for c in self.calls if c["cached"])

    @property
    def failures(self) -> list[dict]:
        return [c for c in self.calls if c["fehler"]]

    @property
    def usd(self) -> Decimal:
        """cost of the calls paid in THIS run (cache hits cost nothing now)"""
        return sum((Decimal(c["usd"]) for c in self.calls if not c["cached"] and c["usd"]), Decimal(0))

    @property
    def pseudonymised_calls(self) -> int:
        return sum(1 for c in self.calls if c.get("pseudonymisiert") is not None)

    @property
    def replacements(self) -> int:
        return sum(c.get("pseudonymisiert") or 0 for c in self.calls)

    def notices(self) -> list[str]:
        """one line per kind of protected term named by answers that were never sent it"""
        return PseudonymSession.notices(k for c in self.calls for k in c.get("hinweise", ()))

    @property
    def seconds(self) -> float:
        return sum(c["sekunden"] for c in self.calls if not c["cached"])

    def lines(self) -> list[str]:
        out = []
        for c in self.calls:
            state = "Cache" if c["cached"] else f"{c['usd']} USD, {c['sekunden']:.0f} s"
            out.append(f"{c['stufe']} {c['von']}..{c['bis']}: {c['seiten']} Seiten, {c['ein']} ein / {c['aus']} aus "
                       f"Tokens, {state}" + (f" - FEHLER: {c['fehler']}" if c["fehler"] else ""))
        return out
