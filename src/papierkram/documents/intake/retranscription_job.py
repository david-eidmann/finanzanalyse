"""One prepared re-transcription (Retranscription.prepare): the opened document, the fields that stay
(kept, changed by hand), the bank rule that checked it and the request for the API - everything local is
done, only the call is left. A caller with many documents makes the calls in parallel and finishes each
on its own thread of control (Retranscription.finish: write and index)."""
from __future__ import annotations

from dataclasses import dataclass

from ..transcription.transcription_request import TranscriptionRequest
from .bank_rule import BankRule


@dataclass(frozen=True)
class RetranscriptionJob:
    doc: object                 # the opened StoredDocument
    owned: frozenset[str]
    kept: tuple[str, ...]
    bank_rule: BankRule
    request: TranscriptionRequest
