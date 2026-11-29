"""What a transcription returns: the transcript (Markdown, page markers '<!-- Seite N -->') and the
metadata the sidecar header is built from. Plain types only; unknown = None (dates, amount,
seiten), "" (texts), () (lists). quelle 'api' | 'lokal'; modell "" and prompt_version 0 for
'lokal'. referenzen: (art, wert) pairs in the order of the paper."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    datum: date | None
    absender: str
    titel: str
    kurzname: str
    zusammenfassung: str
    tags: tuple[str, ...]
    betrag_cent: int | None
    faellig: date | None
    frist: date | None
    frist_text: str
    handlungsbedarf: str
    referenzen: tuple[tuple[str, str], ...]
    seiten: int | None
    quelle: str
    modell: str
    prompt_version: int
    input_tokens: int
    output_tokens: int
