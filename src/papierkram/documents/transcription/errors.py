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
    """the file type cannot become a document (documents/filetypes: FileTypes says which can)"""


class NotPaperworkError(UnsupportedDocumentError):
    """the file is no paper at all by its type (FileTypes: LEFT_OUT - code, programs, decoration) or by
    its content (an html page that is only decoration): left out on purpose, listed as 'ausgelassen'"""


class UnreadableDocumentError(TranscriptionError):
    """the file claims a supported type but cannot be read locally (broken or encrypted PDF, bad
    image). reader_error: the class name of the PDF reader's own exception ('' unknown) - PdfProbe
    reads it to tell an encrypted file from a damaged one"""

    def __init__(self, message: str, reader_error: str = ""):
        super().__init__(message)
        self.reader_error = reader_error


class PasswordProtectedDocumentError(UnreadableDocumentError):
    """a PDF that opens only with a password: never sent (the API cannot read it either)"""


class BrokenDocumentError(UnreadableDocumentError):
    """no PDF at all, or a PDF that no reader can open: never sent"""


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


class TranscriptionStoppedError(TranscriptionError):
    """a document transcribed in page ranges was stopped between two calls (the run's budget said no):
    nothing is stored; usage holds every call made for it"""


class ApiCallError(TranscriptionError):
    """network, authentication, rate limit or server error of the API call"""

    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class ApiAuthenticationError(ApiCallError):
    """the API refused the key (401) or the access with it (403): no further call of this run can
    succeed - the intake stops at once"""


class BatchPendingError(TranscriptionError):
    """the call goes through the Message Batches API (documents/batch): its request is queued for the next
    submit (queued) or waits in an open batch (not queued) - nothing was sent and nothing is billed now. No
    ApiCallError: never retried, never counted as an API failure"""

    def __init__(self, message: str, queued: bool = False):
        super().__init__(message)
        self.queued = queued


class ApiKeyMissingError(TranscriptionError):
    """CLAUDE_API_KEY is neither in the environment nor in <repo>/.env"""


class TranscriptionSettingsError(TranscriptionError):
    """[dokumente] modell / max_output_tokens or a model given on the command line is invalid"""
