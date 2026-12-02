"""The answer of a pseudonymised call cannot be mapped back safely: it holds a placeholder the call never
sent. Nothing of the answer is stored - never a half-mapped header; the call is paid (usage), so it is a paid
failure. (A protected term the outgoing text did not contain is a notice, not this error: PseudonymSession.)"""
from __future__ import annotations

from ..transcription.errors import InvalidTranscriptionResponseError


class PseudonymAnswerError(InvalidTranscriptionResponseError):
    """the message names the kind of the problem, never a term"""
