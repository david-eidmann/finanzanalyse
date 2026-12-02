"""The one mapping from a per-file failure of the intake (the exception where it happened) to its class
on the list 'nicht aufgenommen' (NotFiledReason) - by the exception's type, never by its text, so a
planner or transcriber that raises another error class for the same case needs no change here:

- PaidFailureError (blocked: failed after a paid call before) and every error carrying the usage of
  a paid call (refused, cut off, unreadable or incomplete answer, a stop between page ranges) ->
  api_fehler;
- BankStatementError -> bankunterlage; PasswordProtectedDocumentError -> passwort; Broken/Unreadable
  DocumentError -> nicht_lesbar; DocumentTooLargeError -> zu_gross; DocumentTooLongError -> zu_lang;
  NotPaperworkError (no paper by its type or content) -> keine_unterlage (ausgelassen, not a failure);
  any other UnsupportedDocumentError -> dateityp (its text is the hint of FileTypes); the local
  readers' errors map like a PDF's; RemovedDocumentError (Gunnar removed that content from the
  archive) -> entfernt (ausgelassen); ExcludedSourceError (Gunnar excluded that source, 'dokumente
  ausschliessen') -> ausgeschlossen (ausgelassen);
- anything else (file error, store failure without payment, API error without usage, unexpected)
  -> fehler.
The states of a run that never tried a file (budget, --limit, abort, a twin whose leader failed) are
'nicht_versucht'; the intake sets them itself (NOT_TRIED)."""
from __future__ import annotations

from ..notfiled.not_filed_reason import NotFiledReason
from ..transcription.errors import (DocumentTooLargeError, DocumentTooLongError, NotPaperworkError,
                                    PasswordProtectedDocumentError, UnreadableDocumentError,
                                    UnsupportedDocumentError)
from ..transcription.transcription_usage import TranscriptionUsage
from .bank_statement_error import BankStatementError
from .excluded_source_error import ExcludedSourceError
from .paid_failure_error import PaidFailureError
from .removed_document_error import RemovedDocumentError


class FailureReason:
    NOT_TRIED = NotFiledReason.NOT_TRIED
    # checked in this order: the first matching class wins (a subclass before its base)
    _BY_TYPE = ((PaidFailureError, NotFiledReason.API_FAILURE), (BankStatementError, NotFiledReason.BANK),
                (PasswordProtectedDocumentError, NotFiledReason.PASSWORD),
                (UnreadableDocumentError, NotFiledReason.UNREADABLE),       # BrokenDocumentError included
                (DocumentTooLargeError, NotFiledReason.TOO_LARGE), (DocumentTooLongError, NotFiledReason.TOO_LONG),
                (NotPaperworkError, NotFiledReason.NOT_PAPERWORK),                # before its base class
                (UnsupportedDocumentError, NotFiledReason.FILE_TYPE),
                (RemovedDocumentError, NotFiledReason.REMOVED),     # on the removal record (ausgelassen)
                (ExcludedSourceError, NotFiledReason.EXCLUDED))     # on the exclusion record (ausgelassen)

    @classmethod
    def of(cls, error: BaseException, paid: bool = False) -> NotFiledReason:
        """paid: the failure came after a paid API call (also a store failure after a good paid answer)"""
        if paid or isinstance(getattr(error, "usage", None), TranscriptionUsage):
            return NotFiledReason.API_FAILURE
        for error_type, reason in cls._BY_TYPE:
            if isinstance(error, error_type):
                return reason
        return NotFiledReason.ERROR
