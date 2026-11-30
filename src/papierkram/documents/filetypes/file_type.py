"""One row of FileTypes: an extension and what the archive does with such a file.

extension: lower case with the dot ('' for the row of unknown types); label: German name of the type
for texts ("Excel-Tabelle"); media_type: what the API is told for a TRANSCRIBED file, else '';
reader: key of the local reader for a LOCAL_TEXT file (LocalTextReaders), else ''; reason: code of
the class on the list 'nicht aufgenommen' for a LEFT_OUT or UNSUPPORTED file (NotFiledReason code),
else ''; hint: German sentence for that list - why it is left out, or how Gunnar gets it in."""
from __future__ import annotations

from dataclasses import dataclass

from .file_category import FileCategory


@dataclass(frozen=True)
class FileType:
    extension: str
    category: FileCategory
    label: str
    media_type: str = ""
    reader: str = ""
    reason: str = ""
    hint: str = ""

    @property
    def shown(self) -> str:
        """the extension for texts"""
        return self.extension or "(ohne Endung)"

    @property
    def is_document(self) -> bool:
        """a file of this type can itself become a document of the archive"""
        return self.category in (FileCategory.TRANSCRIBED, FileCategory.LOCAL_TEXT)

    @property
    def is_wanted(self) -> bool:
        """an intake takes the file in hand: a document, or a container whose members may be documents"""
        return self.is_document or self.category == FileCategory.ARCHIVE

    @property
    def is_image(self) -> bool:
        return self.media_type.startswith("image/")

    def refusal(self, name: str) -> str:
        """the sentence for a file of this type that does not become a document"""
        if self.category == FileCategory.LEFT_OUT:
            return f"{name}: {self.label} - {self.hint}"
        if self.category == FileCategory.ARCHIVE:
            return f"{name}: {self.label} - wird entpackt, nicht selbst abgelegt"
        if self.label:
            return f"{name}: {self.label} ('{self.shown}') wird nicht gelesen - {self.hint}"
        return f"{name}: Dateityp '{self.shown}' wird nicht gelesen - {self.hint}"
