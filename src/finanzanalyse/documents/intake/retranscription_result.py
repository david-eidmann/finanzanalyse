"""What a re-transcription did: which model-owned fields it replaced, which hand-set ones it kept."""
from __future__ import annotations

import dataclasses
from decimal import Decimal


@dataclasses.dataclass
class RetranscriptionResult:
    sha256: str
    stored_path: str
    title: str
    replaced: list[str]
    kept: list[str]
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal | None
    matched_akten: list[str] = dataclasses.field(default_factory=list)

    def lines(self) -> list[str]:
        lines = [f"Gunnar, {self.sha256[:8]} {self.stored_path.rsplit('/', 1)[-1]} neu transkribiert "
                 f"({self.title or 'ohne Titel'}).",
                 f"  ersetzt: {', '.join(self.replaced) or 'nichts'}"]
        if self.kept:
            lines.append(f"  behalten (von Hand gesetzt): {', '.join(self.kept)} - mit --alles auch ersetzen")
        lines += [f"  Akte erkannt: {m}" for m in self.matched_akten]
        cost = f", geschätzt {self.cost_usd.quantize(Decimal('0.01'))} USD" if self.cost_usd is not None else ""
        lines.append(f"  Kosten: {self.input_tokens} Eingabe- und {self.output_tokens} Ausgabe-Tokens{cost} "
                     f"({self.model or 'lokal'}).")
        return lines

    def to_dict(self) -> dict:
        return {"id": self.sha256, "ablage": self.stored_path, "titel": self.title, "ersetzt": self.replaced,
                "behalten": self.kept, "akten_erkannt": self.matched_akten, "modell": self.model,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "kosten_usd": str(self.cost_usd) if self.cost_usd is not None else None}
