"""Bank statements never reach the API (hard rule). check() raises BankStatementError when
1. the file lies below a folder named in [ordner] bankunterlagen of regeln/archivquellen.toml (any
   folder of the absolute path as given or resolved; NFC + casefold, fnmatch - SourceRules): the
   whole folder is refused;
2. the banking module recognises it, only through its public classes:
   - PDF: LayoutDetector().parser_for(PdfTextExtractor().read(path)) finds a layout, or raises
     StatementError (a statement in an unknown layout) -> statement; NotAStatementError -> not one;
     any other exception -> refused (fail closed, named);
   - .txt: an importer of ImporterCatalog.IMPORTERS sniffs its first bytes, or its first line is the
     old Sparkasse CSV header -> statement; an error while sniffing -> refused;
3. the file name (or the name it came with, e.g. a mail attachment's) or the local text of all pages
   looks like a statement (StatementSuspicion) - for banks the banking module does not know and for
   scans without a text layer named like a statement;
4. the file lies below a folder named in [ordner] bankunterlagen_gemischt (statements and other
   papers in one folder) and cannot be checked by rules 2 and 3: anything but a PDF (refused by
   check_path before it is read: images, .txt/CSV exports, any other type), a PDF the local reader
   cannot open, a PDF with a page without a text layer (a truly empty page - ScanPageProbe.blank -
   aside), or with a scan page (ScanPageProbe.scan: images cover at least half of it) of fewer than
   PaperShape.MIN_WORDS_PER_PAGE words - a scan whose text layer is only a scan-app footer. A
   born-digital page with little text is checkable: its text layer is all it shows. Page images that
   cannot be read: refused. A mixed folder is the normal guard plus "uncheckable = refused"; only a
   text PDF that passes rules 2 and 3 goes on (fail closed).

The bytes are protected as well (BankCopies: a copy of a file the run refuses as a bank document -
every file below a whole bank folder, the refused files of a mixed one, is_refused_bank_file - or of
a raw file of the bank import is refused by its sha256; a copy of a file a mixed folder releases is not).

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
a text layer, like a scan - unless it lies in a mixed bank folder (rule 4: refused). Every other PDF
still fails closed."""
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
from ..transcription.local_text_extractor import LocalTextExtractor
from ..transcription.page_markers import PageMarkers
from .bank_statement_error import BankStatementError
from .file_inspection import FileInspection
from .paper_shape import PaperShape
from .scan_page_probe import ScanPageProbe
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
        self._mixed(path, local_text, locally_unreadable)

    def check_path(self, path: Path) -> None:
        """rule 1 and the type part of rule 4 (no file is read): run first, so a file below a bank
        folder is refused as such even when it cannot be read"""
        path = Path(path)
        folder = self.rules.is_bank_path(path)
        if folder is not None:
            raise BankStatementError(f"{path.name}: liegt unter dem Bankordner '{folder}' (ganz gesperrt, [ordner] "
                                     f"bankunterlagen in regeln/{SourceRules.FILE_NAME}) - {self.ONLY_LOCAL}")
        if self.rules.is_mixed_bank_path(path) is not None and self._media_type(path) != DocumentMediaType.PDF:
            self._refuse_unchecked(path, f"Dateityp '{path.suffix or '(ohne Endung)'}', nur ein PDF mit "
                                         "Textschicht ist prüfbar")

    def is_refused_bank_file(self, path: Path, original_name: str = "") -> bool:
        """whether the file is refused as a bank document for lying in a bank folder: below a whole
        bank folder, or below a mixed one and refused by check() (anything that fails while reading
        it counts as refused - fail closed). A file outside bank folders: False. For BankCopies:
        only the bytes of a refused file protect their copies elsewhere."""
        path = Path(path)
        if self.rules.is_bank_path(path) is not None:
            return True
        if self.rules.is_mixed_bank_path(path) is None:
            return False
        try:
            self.check_path(path)       # not a PDF: refused without reading it
            inspection = FileInspection.of(path, api=False)
            self.check(path, inspection.local_text, original_name, inspection.locally_unreadable)
        except Exception as e:      # noqa: BLE001 - BankStatementError, unreadable, password ...: refused
            log.info("%s: refused in a mixed bank folder (%s)", path.name, type(e).__name__)
            return True
        return False

    # --- rule 4: a mixed bank folder ------------------------------------------------------------------
    def _mixed(self, path: Path, local_text: str | None, locally_unreadable: bool) -> None:
        """rules 2 and 3 have passed; below a mixed bank folder the file must also have been checkable"""
        if self.rules.is_mixed_bank_path(path) is None:
            return
        if self._media_type(path) != DocumentMediaType.PDF:
            self._refuse_unchecked(path, "kein PDF")
        if locally_unreadable:
            self._refuse_unchecked(path, "PDF lässt sich lokal nicht lesen")
        short = [(n, text) for n, text in self._pages(local_text)
                 if text == LocalTextExtractor.EMPTY_PAGE or len(text.split()) < PaperShape.MIN_WORDS_PER_PAGE]
        if local_text is not None and not short:
            return
        try:
            looks = ScanPageProbe.pages(path)
        except Exception as e:      # noqa: BLE001 - fail closed: what cannot be looked at is not sent
            log.warning("%s: page images not readable", path.name, exc_info=e)
            self._refuse_unchecked(path, f"Bilder der Seiten nicht lesbar ({type(e).__name__})")
        if local_text is None:      # no text layer on any page: only a wholly empty PDF may go on
            short = [(n, LocalTextExtractor.EMPTY_PAGE) for n in range(1, len(looks) + 1)]
        for number, text in short:
            if not 1 <= number <= len(looks):
                self._refuse_unchecked(path, f"Seite {number} nicht gefunden")
            look = looks[number - 1]
            if text == LocalTextExtractor.EMPTY_PAGE:
                if not look.blank:
                    self._refuse_unchecked(path, f"Seite {number} ohne Textschicht")
            elif look.scan:
                self._refuse_unchecked(path, f"Seite {number} ist ein Scan mit zu wenig Text zum Prüfen: "
                                             f"{len(text.split())} Wörter, mindestens "
                                             f"{PaperShape.MIN_WORDS_PER_PAGE} - etwa nur die Fußzeile der Scan-App")

    @staticmethod
    def _pages(local_text: str | None) -> list[tuple[int, str]]:
        """(page number, its text) along the page markers of the local text (no marker: one page)"""
        if local_text is None:
            return []
        matches = list(PageMarkers.PATTERN.finditer(local_text))
        if not matches:
            return [(1, local_text.strip())]
        ends = [m.start() for m in matches[1:]] + [len(local_text)]
        return [(int(m.group(1)), local_text[m.end():end].strip()) for m, end in zip(matches, ends)]

    def _refuse_unchecked(self, path: Path, why: str) -> None:
        folder = self.rules.is_mixed_bank_path(path)
        raise BankStatementError(f"{path.name}: liegt im gemischten Bankordner '{folder}' ([ordner] "
                                 f"bankunterlagen_gemischt) und lässt sich nicht als Kontoauszug ausschließen "
                                 f"({why}) - {self.ONLY_LOCAL}")

    @staticmethod
    def _media_type(path: Path) -> str | None:
        try:
            return DocumentMediaType.of(path)
        except Exception:       # noqa: BLE001 - not a document type
            return None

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
