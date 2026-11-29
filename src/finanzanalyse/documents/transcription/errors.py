"""The named errors of the transcription (German, with the file name).

Deliberate exception to "one class per file", as in core/errors.py: tiny marker classes that
belong together and that callers catch by name. A message never contains the API key: every
text passes SecretScrubber before it gets here (ApiCallError), and nothing else carries text from
outside."""
from ..documents_error import DocumentsError


class TranscriptionError(DocumentsError):
    """a file could not be transcribed; nothing of it is stored"""


class UnsupportedDocumentError(TranscriptionError):
    """the file type cannot be transcribed (only PDF, JPG, PNG; TXT)"""


class UnreadableDocumentError(TranscriptionError):
    """the file claims a supported type but cannot be read (broken or encrypted PDF, bad image)"""


class DocumentTooLargeError(TranscriptionError):
    """bytes, pages or pixels over the API limit - checked locally before the call"""


class TranscriptionRefusedError(TranscriptionError):
    """the model declined the request (stop_reason 'refusal')"""


class TranscriptionTruncatedError(TranscriptionError):
    """the answer hit max_tokens: the transcript would be incomplete, so nothing is stored"""


class InvalidTranscriptionResponseError(TranscriptionError):
    """the answer is not the agreed structure (no JSON, a bad date, a wrong type)"""


class ApiCallError(TranscriptionError):
    """network, authentication, rate limit or server error of the API call"""

    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


class ApiKeyMissingError(TranscriptionError):
    """CLAUDE_API_KEY is neither in the environment nor in <repo>/.env"""


class TranscriptionSettingsError(TranscriptionError):
    """[dokumente] modell / max_output_tokens or a model given on the command line is invalid"""
