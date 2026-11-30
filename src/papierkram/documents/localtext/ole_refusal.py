"""The errors of the readers of the old binary office files (xls, doc, ppt) and of their OLE2
container, built in one place so every refusal reads the same: '<file>: <what> - <how it gets in>'.

hint: the way into the archive for this type, e.g. 'in Excel als .xlsx speichern und neu einwerfen'."""
from __future__ import annotations

from ..transcription.errors import (
    DocumentTooLargeError, PasswordProtectedDocumentError, UnreadableDocumentError)


class OleRefusal:
    def __init__(self, name: str, hint: str):
        self.name = name
        self.hint = hint

    def unreadable(self, what: str) -> UnreadableDocumentError:
        return UnreadableDocumentError(f"{self.name}: {what} - {self.hint}")

    def password(self) -> PasswordProtectedDocumentError:
        return PasswordProtectedDocumentError(
            f"{self.name}: mit Passwort geschützt - ohne Passwort {self.hint}")

    def too_large(self, what: str, size: int, limit: int) -> DocumentTooLargeError:
        return DocumentTooLargeError(
            f"{self.name}: {what} hat {size / 1e6:.1f} MB - zu groß für die lokale Abschrift "
            f"(höchstens {limit / 1e6:.0f} MB)")
