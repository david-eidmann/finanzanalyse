"""What LoanPaymentDeriver found: instalments, how many were split, which not and why, findings."""
from __future__ import annotations

import collections
import dataclasses


@dataclasses.dataclass
class LoanDeriveResult:
    instalments: int = 0
    split: int = 0
    unsplit: list[dict] = dataclasses.field(default_factory=list)    # {transaction_id, booking_date, reason}
    findings: list[str] = dataclasses.field(default_factory=list)    # contradictions between the sources
    sources: collections.Counter = dataclasses.field(default_factory=collections.Counter)  # 'interest:text' -> n

    def add(self, other: "LoanDeriveResult") -> None:
        self.instalments += other.instalments
        self.split += other.split
        self.unsplit += other.unsplit
        self.findings += other.findings
        self.sources.update(other.sources)

    def warnings(self) -> list[str]:
        """German lines for Gunnar: instalments that could not be split, then the contradictions"""
        return [f"Rate {u['transaction_id']} vom {u['booking_date']} nicht in Zinsen und Tilgung aufteilbar: "
                f"{u['reason']}" for u in self.unsplit] + self.findings

    def to_dict(self) -> dict:
        return {"instalments": self.instalments, "split": self.split, "unsplit": self.unsplit,
                "findings": self.findings, "sources": dict(sorted(self.sources.items()))}
