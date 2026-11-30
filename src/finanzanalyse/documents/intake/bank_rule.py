"""The bank rule of the intake - the one entry point: bank statements and bank exports never reach the
API, whatever the file type. It replaces BankStatementGuard at every call site (same surface) and adds
what the guard cannot see in files whose text is read locally (FileCategory.LOCAL_TEXT: csv,
spreadsheets, office documents, html, xml ...). check() raises BankStatementError, in this order:

a. the guard, unchanged: bank folder, banking's PDF/.txt recognition, StatementSuspicion on the names
   and the text (for a LOCAL_TEXT file the guard reads no content - hence b-e), and a mixed bank
   folder ([ordner] bankunterlagen_gemischt), where every type but a checkable text PDF is refused
   (LOCAL_TEXT files, .txt, images and ZIP archives included - check_path, before anything is read);
b. container_name (the file is a member of that zip): the archive's name looks like statements
   (StatementSuspicion) or holds a word of TableTurnoverCheck.NAMES;
then for a file whose name (or original name) is of a LOCAL_TEXT type, for a text file the API reads
itself (.txt: TRANSCRIBED with a text/ media type - an MT940, OFX or csv export saved as .txt), and for
every file that comes with an ExtractedText:
c. a LOCAL_TEXT file without ExtractedText: the content was not read, so it cannot be ruled out; a .txt
   is decoded here (TextDecoding: UTF-16 too) and read as a table by CsvReader, so the table rules apply
   to its first lines (an empty .txt has nothing to check);
d. banking recognises an export (BankExportSniff): in the file's first bytes (a csv as the bank sent
   it) or in a table head (an export saved as a spreadsheet or pasted into a document),
   and for a .txt in its decoded text (a UTF-16 export);
e. the file name, tables or text look like account turnover (TableTurnoverCheck) - its text rule
   (marker) also runs on the file's first bytes, on local_text and on a .txt's decoded text, so an xml
   reader that drops tag names cannot hide a camt file and an MT940 read as a table is still seen.
PDFs and images get only a and b: the guard reads PDFs with banking itself, and the marker words
(camt.053 ...) may well appear in an ordinary bank letter.
Fail closed: an exception in d or e refuses the file. A refused file can still be stored with --lokal
(never an API call) and lands on the list 'nicht aufgenommen' as 'bankunterlage'."""
from __future__ import annotations

import logging
from pathlib import Path

from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..localtext.csv_reader import CsvReader
from ..localtext.extracted_text import ExtractedText
from ..localtext.text_decoding import TextDecoding
from .bank_export_sniff import BankExportSniff
from .bank_statement_error import BankStatementError
from .bank_statement_guard import BankStatementGuard
from .statement_suspicion import StatementSuspicion
from .table_turnover_check import TableTurnoverCheck

log = logging.getLogger("finanzanalyse.documents.intake")


class BankRule:
    ONLY_LOCAL = BankStatementGuard.ONLY_LOCAL

    def __init__(self, guard: BankStatementGuard):
        self.guard = guard

    @property
    def rules(self):
        return self.guard.rules

    def check_path(self, path: Path) -> None:
        self.guard.check_path(path)

    def is_refused_bank_file(self, path: Path, original_name: str = "") -> bool:
        """the guard's (for BankCopies): only PDFs pass check_path in a mixed bank folder, and for a PDF
        check() adds nothing to the guard but the container name, which a file on disk has not"""
        return self.guard.is_refused_bank_file(path, original_name)

    def check(self, path: Path, local_text: str | None, original_name: str = "",
              locally_unreadable: bool = False, *, extracted: ExtractedText | None = None,
              container_name: str = "") -> None:
        """local_text: the text the guard checks (for a LOCAL_TEXT file: extracted.text); extracted: what
        the local reader got out of the file; container_name: the zip the file was unpacked from"""
        path = Path(path)
        self.guard.check(path, local_text, original_name, locally_unreadable)
        name = path.name
        if container_name:
            reason = StatementSuspicion.reason(None, (container_name,))
            word = TableTurnoverCheck.name_word(container_name)
            if reason is not None or word is not None:
                why = reason or f"Name enthält '{word}'"
                raise BankStatementError(f"{name}: stammt aus dem Archiv '{container_name}', das nach "
                                         f"Bankunterlagen aussieht ({why}) - {self.ONLY_LOCAL}")
        names = tuple(dict.fromkeys(n for n in (name, original_name) if n))
        rows = [FileTypes.of(n) for n in names]
        local = any(r.category == FileCategory.LOCAL_TEXT for r in rows)
        plain = any(r.category == FileCategory.TRANSCRIBED and r.media_type.startswith("text/") for r in rows)
        if extracted is None and not (local or plain):
            return
        if extracted is None and local:
            raise BankStatementError(f"{name}: Inhalt nicht lokal gelesen, lässt sich nicht als Bankunterlage "
                                     f"ausschließen - {self.ONLY_LOCAL}")
        try:
            head = BankExportSniff.head(path)
            texts = [head.decode("utf-8", errors="replace"), local_text or ""]
            exports = BankExportSniff.of_bytes(head)
            if extracted is None:       # a text file the API reads itself: decoded and read as a table here
                decoded = TextDecoding.decode(path.read_bytes())
                if not decoded.strip():
                    return
                extracted = CsvReader().read(path)
                texts.append(decoded)
                exports += [e for e in BankExportSniff.of_text(decoded) if e not in exports]
            tables = BankExportSniff.of_tables(extracted.table_heads)
            turnover = (TableTurnoverCheck.reason(extracted, names)
                        or next(filter(None, map(TableTurnoverCheck.marker, texts)), None))
        except Exception as e:      # noqa: BLE001 - fail closed: what cannot be checked is not sent
            log.warning("%s: bank rule check failed", name, exc_info=e)
            raise BankStatementError(f"{name}: lässt sich nicht als Bankunterlage ausschließen "
                                     f"({type(e).__name__}: {e}) - {self.ONLY_LOCAL}") from None
        if exports:
            raise BankStatementError(f"{name}: ist ein Bankexport ({', '.join(exports)}) - {self.ONLY_LOCAL}")
        if tables:
            raise BankStatementError(f"{name}: enthält einen Bankexport als Tabelle ({', '.join(tables)}) - "
                                     f"{self.ONLY_LOCAL}")
        if turnover is not None:
            raise BankStatementError(f"{name}: sieht nach Kontoumsätzen aus ({turnover}) - {self.ONLY_LOCAL}")
