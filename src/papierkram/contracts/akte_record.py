"""One Akte as read from its akte.toml (or, without that file, only its key and folder name)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from ..core.money import Money
from .contract_term import ContractTerm
from .dated_note import DatedNote
from .payee import Payee
from .premium import Premium


@dataclass(frozen=True)
class AkteRecord:
    akte_key: str                           # '<bereich>/<akte>'
    title: str
    provider: str | None = None
    kind: str | None = None
    contract_number: str | None = None
    status: str = "active"                  # DB value, see ContractStatus
    term: ContractTerm = field(default_factory=ContractTerm)
    payment_interval_months: int | None = None
    payees: tuple[Payee, ...] = ()
    premiums: tuple[Premium, ...] = ()      # as written, superseded ones included
    notes: tuple[DatedNote, ...] = ()
    notes_file: str | None = None           # pointer to the free notes, relative to the Akte
    toml_sha256: str | None = None          # None: the Akte has no akte.toml

    @property
    def area(self) -> str:
        return self.akte_key.split("/", 1)[0]

    @property
    def has_toml(self) -> bool:
        return self.toml_sha256 is not None

    def source_documents(self) -> list[str]:
        """the quelle texts of premiums and dated notes, sorted, each once (documents module resolves them)"""
        return sorted({x.source_document for x in (*self.premiums, *self.notes) if x.source_document})

    def effective_premiums(self) -> list[Premium]:
        """one premium per valid_from, the one set last wins; sorted by valid_from. A replaced one
        is named in the winner's note so the index keeps the information."""
        by_start: dict[dt.date, list[Premium]] = {}
        for p in self.premiums:
            by_start.setdefault(p.valid_from, []).append(p)
        result = []
        for start in sorted(by_start):
            group = sorted(by_start[start], key=lambda p: p.set_on or dt.date.min)
            winner = group[-1]
            if len(group) > 1:
                replaced = "; ".join(f"ersetzt {Money.format(p.amount_cents)} vom {p.set_on or 'unbekannt'}"
                                     for p in group[:-1])
                note = f"{winner.note}; {replaced}" if winner.note else replaced
                winner = Premium(winner.valid_from, winner.amount_cents, winner.interval_months,
                                 winner.set_on, winner.source_document, note)
            result.append(winner)
        return result

    def current_premium(self, today: dt.date) -> Premium | None:
        """the premium in force today (latest valid_from <= today), else the earliest future one"""
        effective = self.effective_premiums()
        past = [p for p in effective if p.valid_from <= today]
        if past:
            return past[-1]
        return effective[0] if effective else None
