"""A local reader for one family of file types (one subclass per file; LocalTextReaders knows them
by the key FileType.reader).

read(path) returns the ExtractedText or raises - German message that starts with the file name:
- PasswordProtectedDocumentError: the file opens only with a password;
- DocumentTooLargeError: over a limit of LocalTextLimits (bytes of the file, of an inner part);
- NotPaperworkError: the file has no content of its own (an html page that is only decoration);
- UnreadableDocumentError: everything else - broken, not the format its name claims, or without any
  readable text. A reader never returns a guess: what it cannot read for sure, it refuses.
A reader only reads `path`; it writes nothing, follows no link and loads nothing from outside."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from .extracted_text import ExtractedText


class LocalTextReader(ABC):
    @abstractmethod
    def read(self, path: Path) -> ExtractedText:
        ...
