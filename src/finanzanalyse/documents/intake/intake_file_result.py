"""What the intake did with one source - for Gunnar (IntakeReportText) and for agents (to_dict)."""
from __future__ import annotations

import dataclasses
from decimal import Decimal


@dataclasses.dataclass
class IntakeFileResult:
    STORED, KNOWN, WAITING, FAILED, CHECKED = "gespeichert", "schon im Archiv", "wartet", "fehlgeschlagen", "geprüft"

    source: str                        # the source path as given / found
    origin: str                        # IntakeSource.origin
    route: str                         # 'api' | 'lokal'
    status: str = CHECKED
    sha256: str | None = None
    stored_path: str | None = None     # 'dokumente/<jahr>/<datei>'
    title: str = ""
    tags: tuple[str, ...] = ()
    akten: tuple[str, ...] = ()
    matched_akten: list[str] = dataclasses.field(default_factory=list)   # 'haus/x (über Vertragsnummer ...)'
    added: list[str] = dataclasses.field(default_factory=list)           # duplicate: presets merged
    source_removed: bool = False
    reason: str | None = None          # failed: why; dry-run: why it would fail
    kind: str | None = None            # 'pdf', 'jpg', ...
    size_bytes: int | None = None
    pages: int | None = None
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal | None = None

    @property
    def ok(self) -> bool:
        return self.status != self.FAILED

    @property
    def file_name(self) -> str:
        return self.source.replace("\\", "/").rsplit("/", 1)[-1]

    def to_dict(self) -> dict:
        return {"quelle": self.source, "herkunft": self.origin, "weg": self.route, "status": self.status,
                "id": self.sha256, "ablage": self.stored_path, "titel": self.title, "tags": list(self.tags),
                "akten": list(self.akten), "akten_erkannt": list(self.matched_akten), "ergaenzt": list(self.added),
                "quelle_entfernt": self.source_removed, "grund": self.reason, "typ": self.kind,
                "groesse": self.size_bytes, "seiten": self.pages, "modell": self.model,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "kosten_usd": str(self.cost_usd) if self.cost_usd is not None else None}
