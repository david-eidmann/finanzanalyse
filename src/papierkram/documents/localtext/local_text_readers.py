"""The one entry point of the local readers: read(path) -> ExtractedText for a file whose type has a
reader (FileTypes: category LOCAL_TEXT, FileType.reader = key of READERS). Readers are named as
'module:Class' inside this package and loaded on first use."""
from __future__ import annotations

import importlib
from pathlib import Path

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..transcription.errors import DocumentTooLargeError, UnsupportedDocumentError
from .extracted_text import ExtractedText
from .local_text_limits import LocalTextLimits
from .local_text_reader import LocalTextReader


class LocalTextReaders:
    READERS = {
        "docx": "docx_reader:DocxReader",
        "xlsx": "xlsx_reader:XlsxReader",
        "pptx": "pptx_reader:PptxReader",
        "odf": "odf_reader:OdfReader",
        "csv": "csv_reader:CsvReader",
        "html": "html_reader:HtmlReader",
        "xml": "xml_reader:XmlReader",
        "ics": "ics_reader:IcsReader",
        "pkpass": "pkpass_reader:PkpassReader",
        "xls": "xls_reader:XlsReader",
        "doc": "doc_reader:DocReader",
        "ppt": "ppt_reader:PptReader",
        "mailtext": "mail_conversation_reader:MailConversationReader",
    }

    @classmethod
    def reads(cls, path: Path | str) -> bool:
        return FileTypes.of(path).category == FileCategory.LOCAL_TEXT

    @classmethod
    def reader_for(cls, path: Path | str) -> LocalTextReader:
        file_type = FileTypes.of(path)
        target = cls.READERS.get(file_type.reader) if file_type.category == FileCategory.LOCAL_TEXT else None
        if target is None:
            raise UnsupportedDocumentError(file_type.refusal(Path(path).name))
        module_name, class_name = target.split(":")
        module = importlib.import_module(f"{__package__}.{module_name}")
        return getattr(module, class_name)()

    @classmethod
    def read(cls, path: Path | str) -> ExtractedText:
        path = Path(path)
        reader = cls.reader_for(path)
        size = path.stat().st_size
        if size > LocalTextLimits.MAX_FILE_BYTES:
            raise DocumentTooLargeError(
                f"{path.name}: {size / 1e6:.1f} MB - zu groß für die lokale Abschrift "
                f"(höchstens {LocalTextLimits.MAX_FILE_BYTES / 1e6:.0f} MB)")
        return reader.read(path)
