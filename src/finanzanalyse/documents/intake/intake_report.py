"""What one intake run did: a result per source, notes (folders not read, ...), the deadlines of the
documents it stored (open ones and those already lapsed at intake, DeadlineList.for_intake), and the
tokens and estimated cost (failed calls included)."""
from __future__ import annotations

import dataclasses
from decimal import Decimal

from ..archive.deadline_entry import DeadlineEntry
from .intake_file_result import IntakeFileResult


@dataclasses.dataclass
class IntakeReport:
    dry_run: bool = False
    results: list[IntakeFileResult] = dataclasses.field(default_factory=list)
    notes: list[str] = dataclasses.field(default_factory=list)
    deadlines: list[DeadlineEntry] = dataclasses.field(default_factory=list)
    aborted: str | None = None       # why the run stopped early (a refused key); the rest was not tried

    def with_status(self, status: str) -> list[IntakeFileResult]:
        return [r for r in self.results if r.status == status]

    @property
    def failed(self) -> list[IntakeFileResult]:
        return self.with_status(IntakeFileResult.FAILED)

    @property
    def ok(self) -> bool:
        return not self.failed and not self.aborted

    @property
    def stored_any(self) -> bool:
        return any(r.status in (IntakeFileResult.STORED, IntakeFileResult.KNOWN) and not self.dry_run
                   for r in self.results)

    @property
    def input_tokens(self) -> int:
        return sum(r.input_tokens for r in self.results)

    @property
    def output_tokens(self) -> int:
        return sum(r.output_tokens for r in self.results)

    @property
    def cost_usd(self) -> Decimal:
        """estimated cost of the calls whose model has a known price"""
        return sum((r.cost_usd for r in self.results if r.cost_usd is not None), Decimal(0))

    @property
    def unpriced_models(self) -> list[str]:
        return sorted({r.model for r in self.results if r.output_tokens and r.cost_usd is None})

    @property
    def models(self) -> list[str]:
        return sorted({r.model for r in self.results if r.model})

    def to_dict(self) -> dict:
        counts = {}
        for r in self.results:
            counts[r.status] = counts.get(r.status, 0) + 1
        return {"probelauf": self.dry_run, "anzahl": counts, "dateien": [r.to_dict() for r in self.results],
                "zu_tun": [e.to_dict() for e in self.deadlines],
                "kosten": {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                           "usd": str(self.cost_usd.quantize(Decimal("0.0001"))), "modelle": self.models,
                           "ohne_preis": self.unpriced_models},
                "hinweise": list(self.notes), "fehlgeschlagen": len(self.failed), "abgebrochen": self.aborted}
