"""Bank statements never reach the API (hard rule). check() raises BankStatementError when
1. the file lies below a folder named in [ordner] bankunterlagen of regeln/archivquellen.toml (any
   folder of the absolute path as given or resolved; NFC + casefold, fnmatch - SourceRules);
2. the banking module recognises it, only through its public classes:
   - PDF: LayoutDetector().parser_for(PdfTextExtractor().read(path)) finds a layout, or raises
     StatementError (a statement in an unknown layout) -> statement; NotAStatementError -> not one;
     any other exception -> refused (fail closed, named);
   - .txt: an importer of ImporterCatalog.IMPORTERS sniffs its first bytes, or its first line is the
     old Sparkasse CSV header -> statement; an error while sniffing -> refused;
3. the file name (or the name it came with, e.g. a mail attachment's) or the local text of all pages
   looks like a statement (StatementSuspicion) - for banks the banking module does not know and for
   scans without a text layer named like a statement.

The bytes are protected as well (BankCopies: a copy of a file below a bank folder of the run or of
a raw file of the bank import is refused by its sha256).

Run in the intake's first pass for every source that would go to the API, and again at the last
gate (Intake.transcriber_for) and before 'dokumente transkribieren' sends an archived original.
Rules 1 and 3 are cheap and always run again; rule 2 reads the PDF, so a "not a statement" verdict
is remembered for the same file (path, size, mtime) within one guard - a file that changed is read
again. A scan without a text layer can only be caught by rule 1, its name (rule 3) and the preview.

A PDF the local reader cannot open but that may go to the API (FileInspection.locally_unreadable:
not password-protected, not broken) cannot be checked by its content either: rule 2 is skipped for
it (the banking reader rests on the same pdfminer and cannot read it; it also keeps the file open
when it fails, which would lock the file on Windows), so it is NOT refused for being unreadable -
rule 1, its name (rule 3) and BankCopies still apply, and the preview shows it in the group without
a text layer, like a scan. Every other PDF still fails closed."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ...banking.bank_file_importer import BankFileImporter
from ...banking.importer_catalog import ImporterCatalog
from ...banking.pdf.layout_detector import LayoutDetector
from ...banking.pdf.not_a_statement_error import NotAStatementError
from ...banking.pdf.pdf_text_extractor import PdfTextExtractor
from ...banking.pdf.statement_error import StatementError
from ..transcription.document_media_type import DocumentMediaType
from .bank_statement_error import BankStatementError
from .source_rules import SourceRules
from .statement_suspicion import StatementSuspicion

log = logging.getLogger("finanzanalyse.documents.intake")


class BankStatementGuard:
    ONLY_LOCAL = "geht nie an die API; nur mit --lokal ablegen"

    def __init__(self, rules: SourceRules):
        self.rules = rules
        self._cleared: set[tuple[str, int, int]] = set()

    def check(self, path: Path, local_text: str | None, original_name: str = "",
              locally_unreadable: bool = False) -> None:
        """original_name: the name the file came with (a mail attachment's name), checked as well;
        locally_unreadable: the local reader could not open this PDF (FileInspection) - a banking
        module that cannot read it either does not refuse it for that alone"""
        path = Path(path)
        self.check_path(path)
        self._banking(path, locally_unreadable)
        names = tuple(dict.fromkeys(n for n in (path.name, original_name) if n))
        reason = StatementSuspicion.reason(local_text, names)
        if reason is not None:
            raise BankStatementError(f"{path.name}: sieht nach einem Kontoauszug aus ({reason}) - "
                                     f"{self.ONLY_LOCAL}")

    def check_path(self, path: Path) -> None:
        """rule 1 alone (no file is read): run first, so a file below a bank folder is refused as such
        even when it cannot be read"""
        folder = self.rules.is_bank_path(path)
        if folder is not None:
            raise BankStatementError(f"{Path(path).name}: liegt unter dem Ordner '{folder}' (Bankunterlagen, "
                                     f"regeln/{SourceRules.FILE_NAME}) - {self.ONLY_LOCAL}")

    # --- rule 2: the banking module ------------------------------------------------------------------
    def _banking(self, path: Path, locally_unreadable: bool) -> None:
        try:
            media_type = DocumentMediaType.of(path)
        except Exception:       # noqa: BLE001 - not a document type: it never goes anywhere
            return
        if media_type not in (DocumentMediaType.PDF, DocumentMediaType.TEXT):
            return
        key = self._key(path)
        if key is not None and key in self._cleared:
            return
        if media_type == DocumentMediaType.PDF:
            if locally_unreadable:      # content unknown, like a scan (see above); never cleared
                log.info("%s: statement check impossible, PDF not readable locally", path.name)
                return
            self._pdf(path)
        else:
            self._text(path)
        if key is not None:
            self._cleared.add(key)

    def _pdf(self, path: Path) -> None:
        name = path.name
        try:
            LayoutDetector().parser_for(PdfTextExtractor().read(path))
        except NotAStatementError:
            return
        except StatementError as e:
            raise BankStatementError(f"{name}: ist ein Kontoauszug in unbekanntem Layout ({e}) - "
                                     f"{self.ONLY_LOCAL}") from None
        except Exception as e:      # noqa: BLE001 - fail closed: what cannot be checked is not sent
            log.warning("%s: statement check failed", name, exc_info=e)
            raise BankStatementError(f"{name}: lässt sich nicht als Kontoauszug ausschließen "
                                     f"({type(e).__name__}: {e}) - sicherheitshalber nicht an die API") from None
        raise BankStatementError(f"{name}: ist ein Kontoauszug (vom Bankimport erkannt) - {self.ONLY_LOCAL}")

    def _text(self, path: Path) -> None:
        name = path.name
        try:
            with open(path, "rb") as f:
                head = f.read(BankFileImporter.SNIFF_BYTES)
            first_line = head.split(b"\n", 1)[0].rstrip(b"\r").decode("cp1252", errors="replace")
            legacy = self._fields(first_line) == ImporterCatalog.SPARKASSE_LEGACY_HEADER
            hits = [cls.LABEL for cls in ImporterCatalog.IMPORTERS if cls.sniff(head)]
        except Exception as e:      # noqa: BLE001 - fail closed
            log.warning("%s: statement check failed", name, exc_info=e)
            raise BankStatementError(f"{name}: lässt sich nicht als Bankexport ausschließen "
                                     f"({type(e).__name__}: {e}) - sicherheitshalber nicht an die API") from None
        if legacy or hits:
            what = ", ".join(hits) or "altes Sparkasse-CSV"
            raise BankStatementError(f"{name}: ist ein Bankexport ({what}) - {self.ONLY_LOCAL}")

    @staticmethod
    def _fields(line: str) -> tuple[str, ...]:
        try:
            return tuple(BankFileImporter.split_fields(line))
        except Exception:       # noqa: BLE001 - garbled bytes: no header either
            return ()

    @staticmethod
    def _key(path: Path) -> tuple[str, int, int] | None:
        try:
            stat = path.stat()
        except OSError:
            return None
        return os.path.normcase(os.path.abspath(path)), stat.st_size, stat.st_mtime_ns
