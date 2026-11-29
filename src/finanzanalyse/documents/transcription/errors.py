"""The named errors of the transcription (German, with the file name).

Deliberate exception to "one class per file", as in core/errors.py: tiny marker classes that
belong together and that callers catch by name. A message never contains the API key: every
text passes SecretScrubber before it gets here (ApiCallError), and nothing else carries text from
outside."""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..documents_error import DocumentsError

if TYPE_CHECKING:
    from .transcription_usage import TranscriptionUsage


class TranscriptionError(DocumentsError):
    """a file could not be transcribed; nothing of it is stored. usage: the tokens of an API call
    that was made and billed although its answer is not used (refusal, truncated, incomplete)"""

    usage: TranscriptionUsage | None = None

    def with_usage(self, usage: TranscriptionUsage | None) -> "TranscriptionError":
        self.usage = usage
        return self


class UnsupportedDocumentError(TranscriptionError):
    """the file type cannot be transcribed (only PDF, JPG, PNG; TXT)"""


class UnreadableDocumentError(TranscriptionError):
    """the file claims a supported type but cannot be read (broken or encrypted PDF, bad image)"""


class DocumentTooLargeError(TranscriptionError):
    """bytes, pages or pixels over the API limit - checked locally before the call"""


class TranscriptionRefusedError(TranscriptionError):
    """the model declined the request (stop_reason 'refusal')"""


class TranscriptionTruncatedError(TranscriptionError):
    """the answer hit max_tokens: the transcript would be incomplete, so nothing is stored. max_tokens:
    the limit of that call (None: not known) - the intake remembers the paid failure per sha256"""

    def __init__(self, message: str, max_tokens: int | None = None):
        super().__init__(message)
        self.max_tokens = max_tokens


class DocumentTooLongError(TranscriptionError):
    """the document is estimated to need more output tokens than one answer may have (pages or local
    text length) - refused locally, before a call is paid ('zu lang für einen Aufruf')"""


class InvalidTranscriptionResponseError(TranscriptionError):
    """the answer is not the agreed structure (no JSON, a bad date, a wrong type)"""


class TranscriptionIncompleteError(TranscriptionError):
    """the transcript lacks page markers of pages the file has: it would look complete, so nothing is
    stored"""


class ApiCallError(TranscriptionError):
    """network, authentication, rate limit or server error of the API call"""

    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class ApiAuthenticationError(ApiCallError):
    """the API refused the key (401) or the access with it (403): no further call of this run can
    succeed - the intake stops at once"""


class ApiKeyMissingError(TranscriptionError):
    """CLAUDE_API_KEY is neither in the environment nor in <repo>/.env"""


class TranscriptionSettingsError(TranscriptionError):
    """[dokumente] modell / max_output_tokens or a model given on the command line is invalid"""
