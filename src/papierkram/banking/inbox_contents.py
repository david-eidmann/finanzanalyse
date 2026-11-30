"""What waits in daten/inbox/ for 'papierkram status': bank files still to import, and PDFs that are no
statement (letters, information sheets) - those are documents for the archive
('papierkram dokumente intake <Datei>' or moved to inbox/dokumente/), not pending imports. A PDF counts as a document only when the
statement reader itself says so (NotAStatementError); an unreadable PDF or one in an unknown
statement layout stays a bank file, the import reports it."""
from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from ..core.errors import UserError
from .pdf.layout_detector import LayoutDetector
from .pdf.not_a_statement_error import NotAStatementError
from .pdf.pdf_text_extractor import PdfTextExtractor
from .pdf.sparkasse_pdf_importer import SparkassePdfImporter

log = logging.getLogger("papierkram.banking.inbox")


@dataclasses.dataclass(frozen=True)
class InboxContents:
    bank_files: tuple[str, ...]
    documents: tuple[str, ...]

    @classmethod
    def of(cls, paths: list[Path]) -> "InboxContents":
        bank, documents = [], []
        for path in paths:
            (documents if cls._is_document(path) else bank).append(path.name)
        return cls(tuple(bank), tuple(documents))

    @staticmethod
    def _is_document(path: Path) -> bool:
        with open(path, "rb") as f:
            head = f.read(1024)
        if not SparkassePdfImporter.sniff(head):
            return False
        try:
            LayoutDetector().parser_for(PdfTextExtractor().read(path))
        except NotAStatementError:
            return True
        except UserError as e:   # unreadable or unknown layout: the import will say why
            log.info("inbox file %s counted as bank file: %s", path.name, e)
        return False
