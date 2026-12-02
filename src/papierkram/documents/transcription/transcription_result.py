"""What a transcription returns: the transcript (Markdown, page markers '<!-- Seite N -->') and the
metadata the sidecar header is built from. Plain types only; unknown = None (dates, amount,
seiten), "" (texts), () (lists). quelle 'api' | 'lokal'; modell "" and prompt_version 0 for
'lokal'. referenzen: (art, wert) pairs in the order of the paper. input_tokens counts all input;
cache_write_tokens and cache_read_tokens are the cached parts of it (for the cost, usage).

usage_detail: the full usage when the flat token fields cannot price it alone - attempts on another
model (refusal fallback) or several calls (a document in page ranges, RangedTranscriber); usage then
returns it, so cost() prices every part at its own model and cache price and calls counts the paid
API calls. The flat fields are its sums.

pseudonymised: the call sent only text and that text was pseudonymised (documents/pseudonym): the number
of replacements made (0 = nothing to replace); None for a call that was not (PDF, image, local).
pseudonym_unsent: the kinds of protected terms its answer named that the call never sent (a notice of the run,
PseudonymSession.notices; the answer is stored)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ..classification.classification import Classification
from .transcription_usage import TranscriptionUsage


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
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    usage_detail: TranscriptionUsage | None = None
    pseudonymised: int | None = None      # replacements of a pseudonymised text call; None = not one
    classification: Classification | None = None    # wichtigkeit/kategorie of the answer; None = not asked
    pseudonym_unsent: tuple[str, ...] = ()          # kinds of protected terms the answer named but never sent

    @property
    def usage(self) -> TranscriptionUsage:
        if self.usage_detail is not None:
            return self.usage_detail
        return TranscriptionUsage(self.modell, self.input_tokens, self.output_tokens, self.cache_write_tokens,
                                  self.cache_read_tokens)
