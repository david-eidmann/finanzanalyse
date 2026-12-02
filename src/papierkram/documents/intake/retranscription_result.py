"""What a re-transcription did: which model-owned fields it replaced, which hand-set ones it kept."""
from __future__ import annotations

import dataclasses

from ..pseudonym.pseudonym_session import PseudonymSession
from ..transcription.transcription_usage import TranscriptionUsage


@dataclasses.dataclass
class RetranscriptionResult:
    sha256: str
    stored_path: str
    title: str
    replaced: list[str]
    kept: list[str]
    usage: TranscriptionUsage
    matched_akten: list[str] = dataclasses.field(default_factory=list)
    pseudonymised: int | None = None    # a pseudonymised text call: its replacements (counts only)
    pseudonym_unsent: tuple[str, ...] = ()   # kinds of protected terms the answer named, never sent (notice)

    def lines(self) -> list[str]:
        lines = [f"Gunnar, {self.sha256[:8]} {self.stored_path.rsplit('/', 1)[-1]} neu transkribiert "
                 f"({self.title or 'ohne Titel'}).",
                 f"  ersetzt: {', '.join(self.replaced) or 'nichts'}"]
        if self.kept:
            lines.append(f"  behalten (von Hand gesetzt): {', '.join(self.kept)} - mit --alles auch ersetzen")
        lines += [f"  Akte erkannt: {m}" for m in self.matched_akten]
        calls = f" ({self.usage.calls} Aufrufe, Seitenbereiche)" if self.usage.calls > 1 else ""
        lines.append(f"  Kosten: {self.usage.cost_text()}{calls}.")
        if self.pseudonymised is not None:
            lines.append(f"  pseudonymisiert gesendet ({self.pseudonymised} Ersetzungen).")
        lines += [f"  Hinweis: {n}" for n in PseudonymSession.notices(self.pseudonym_unsent)]
        return lines

    def to_dict(self) -> dict:
        return {"id": self.sha256, "ablage": self.stored_path, "titel": self.title, "ersetzt": self.replaced,
                "behalten": self.kept, "akten_erkannt": self.matched_akten, **self.usage_dict(self.usage)}

    @staticmethod
    def usage_dict(usage: TranscriptionUsage) -> dict:
        """the cost fields of the JSON, also for a failed call"""
        cost = usage.cost()
        return {"modell": usage.model, "input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens,
                "kosten_usd": str(cost) if cost is not None else None, "aufrufe": usage.calls}
