"""What one 'papierkram categorize' run found: how many bookings each rule took, how many are manual,
how much stays unclear - by count and by absolute volume (own transfers excluded from the volumes)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class UnclearCounterparty:
    name: str
    bookings: int
    volume_cents: int                      # sum of the absolute amounts


@dataclass(frozen=True)
class CategorizeResult:
    bookings: int
    by_rule: dict[str, int]                # rule name -> bookings it matched (file order, zeros included)
    manual: int                            # bookings with a manual assignment
    unclear: int                           # bookings whose effective category is the 'unklar' one
    unclear_volume_cents: int              # absolute volume of those, own transfers excluded
    total_volume_cents: int                # absolute volume of all bookings, own transfers excluded
    rule_writes: int = 0                   # rule assignment rows written by this run
    unclear_counterparties: list[UnclearCounterparty] = field(default_factory=list)  # largest first

    @property
    def unmatched_rules(self) -> list[str]:
        return [name for name, count in self.by_rule.items() if count == 0]

    @property
    def unclear_share(self) -> float:
        return self.unclear / self.bookings if self.bookings else 0.0

    @property
    def unclear_volume_share(self) -> float:
        return self.unclear_volume_cents / self.total_volume_cents if self.total_volume_cents else 0.0

    def to_dict(self) -> dict:
        return {
            "bookings": self.bookings, "manual": self.manual, "unclear": self.unclear,
            "unclear_share": round(self.unclear_share, 4),
            "unclear_volume_cents": self.unclear_volume_cents, "total_volume_cents": self.total_volume_cents,
            "unclear_volume_share": round(self.unclear_volume_share, 4),
            "rule_writes": self.rule_writes, "by_rule": dict(self.by_rule),
            "unmatched_rules": self.unmatched_rules,
            "unclear_counterparties": [{"name": c.name, "bookings": c.bookings, "volume_cents": c.volume_cents}
                                       for c in self.unclear_counterparties],
        }
