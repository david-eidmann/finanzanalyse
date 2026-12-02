"""The pseudonymiser cannot run (a broken term list in settings.toml, an internal error while masking):
the text call is NOT sent - fail closed; the item is listed like any other failure (nothing paid)."""
from __future__ import annotations

from ..transcription.errors import TranscriptionError


class PseudonymError(TranscriptionError):
    """no call made; the message names the case, never a term"""
