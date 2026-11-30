"""Is this one of banking's bank files? The entry point for other modules ('papierkram eingang' asks it
before anything else may happen to a dropped file). Nothing is written; the file is only read.

- its first bytes are sniffed by exactly one importer of ImporterCatalog.IMPORTERS: an export
  (csv) -> importable;
- the first line is the old Sparkasse CSV header, or the bytes fit several importers -> a bank file
  that cannot be imported (the import names why);
- a PDF (every PDF is sniffed by the statement importer) is read by the statement reader: a known
  layout -> importable; a statement in an unknown layout (StatementError) -> not importable;
  NotAStatementError (a bank letter, a scan without text, any other paper) -> no bank file;
- anything else -> no bank file. A PDF the reader cannot open is no bank file *for banking*: whoever
  takes it next (the document intake) applies its own fail-closed bank rule.
Whether its bookings parse is the import's business (ImportService.preview / try_import)."""
from __future__ import annotations

import logging
from pathlib import Path

from .bank_file_importer import BankFileImporter
from .bank_file_verdict import BankFileVerdict
from .importer_catalog import ImporterCatalog
from .pdf.layout_detector import LayoutDetector
from .pdf.not_a_statement_error import NotAStatementError
from .pdf.pdf_text_extractor import PdfTextExtractor
from .pdf.sparkasse_pdf_importer import SparkassePdfImporter
from .pdf.statement_error import StatementError

log = logging.getLogger("papierkram.banking.recognition")


class BankFileRecognition:
    def __init__(self, catalog: ImporterCatalog | None = None):
        self.catalog = catalog or ImporterCatalog()

    def of(self, path: Path) -> BankFileVerdict:
        V = BankFileVerdict
        path = Path(path)
        with open(path, "rb") as f:
            head = f.read(BankFileImporter.SNIFF_BYTES)
        first_line = head.split(b"\n", 1)[0].rstrip(b"\r").decode("cp1252", errors="replace")
        if self._fields(first_line) == ImporterCatalog.SPARKASSE_LEGACY_HEADER:
            return V(V.NOT_IMPORTABLE, "altes Sparkasse-CSV (11 Spalten)",
                     "altes Format - bitte im Online-Banking als 'CSV-CAMT' exportieren")
        hits = [cls for cls in self.catalog.IMPORTERS if cls.sniff(head)]
        if len(hits) > 1:
            return V(V.NOT_IMPORTABLE, ", ".join(c.LABEL for c in hits), "passt zu mehreren Formaten")
        if not hits:
            return V(V.NO_BANK_FILE, reason="kein bekanntes Bankformat")
        if hits[0] is not SparkassePdfImporter:
            return V(V.IMPORTABLE, hits[0].LABEL)
        return self._pdf(path)

    @staticmethod
    def _pdf(path: Path) -> BankFileVerdict:
        V = BankFileVerdict
        label = SparkassePdfImporter.LABEL
        try:
            LayoutDetector().parser_for(PdfTextExtractor().read(path))
        except NotAStatementError as e:
            return V(V.NO_BANK_FILE, reason=str(e))
        except StatementError as e:
            return V(V.NOT_IMPORTABLE, label, str(e))
        except Exception as e:      # noqa: BLE001 - unreadable for banking: the next owner decides, fail closed
            log.info("%s: not readable as a statement (%s: %s)", path.name, type(e).__name__, e)
            return V(V.NO_BANK_FILE, reason=f"als Kontoauszug nicht lesbar ({type(e).__name__})")
        return V(V.IMPORTABLE, label)

    @staticmethod
    def _fields(line: str) -> tuple[str, ...]:
        try:
            return tuple(BankFileImporter.split_fields(line))
        except Exception:       # noqa: BLE001 - garbled bytes: no header either
            return ()
