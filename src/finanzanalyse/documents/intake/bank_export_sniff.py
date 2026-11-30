"""Does the banking module recognise these bytes or these tables as one of its exports? Asked only
through banking's public classes: every importer of ImporterCatalog.IMPORTERS sniffs, and the first
line is compared with ImporterCatalog.SPARKASSE_LEGACY_HEADER (split by BankFileImporter.split_fields).

- head(path): the first BankFileImporter.SNIFF_BYTES bytes of a file - a csv export as it came from
  the bank.
- of_bytes(head): the labels of the formats that recognise these bytes ([] = none).
- of_text(text): the same for a decoded text (a .txt saved as UTF-16), encoded cp1252 and utf-8.
- of_tables(table_heads): the same for the tables of a spreadsheet or document (an export opened in
  Excel and saved as xlsx/ods/xls, or pasted into a document). Every table is rendered as csv lines
  (';', quoted only where needed, trailing empty cells dropped - Excel strips the export's quotes and
  pads rows) starting at EVERY row of its head, so an export below a title row or a note is found too;
  each rendering is sniffed encoded cp1252 (Sparkasse) and utf-8 (Consorsbank). The Sparkasse formats
  are recognised by their header row, Consorsbank by its section titles ('Allgemeine Informationen'
  first, 'Kontoumsätze' further down) - both survive a re-save, dates and numbers reformatted by the
  spreadsheet do not matter. The PDF importer only looks for '%PDF-' and finds nothing in a table.

An exception is not caught here: the caller (BankRule) refuses the file, fail closed.

The few lines of of_bytes repeat BankStatementGuard._text (the guard file is changed by another work
package at the same time); once that is merged the guard should call of_bytes instead."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from ...banking.bank_file_importer import BankFileImporter
from ...banking.importer_catalog import ImporterCatalog


class BankExportSniff:
    LEGACY = "altes Sparkasse-CSV"
    ENCODINGS = ("cp1252", "utf-8")

    @staticmethod
    def head(path: Path) -> bytes:
        with open(path, "rb") as f:
            return f.read(BankFileImporter.SNIFF_BYTES)

    @classmethod
    def of_bytes(cls, head: bytes) -> list[str]:
        first_line = head.split(b"\n", 1)[0].rstrip(b"\r").decode("cp1252", errors="replace")
        hits = [importer.LABEL for importer in ImporterCatalog.IMPORTERS if importer.sniff(head)]
        if cls._fields(first_line) == ImporterCatalog.SPARKASSE_LEGACY_HEADER:
            hits.append(cls.LEGACY)
        return hits

    @classmethod
    def of_tables(cls, table_heads: tuple[tuple[tuple[str, ...], ...], ...]) -> list[str]:
        hits: list[str] = []
        for table in table_heads:
            for start in range(len(table)):
                hits += [h for h in cls.of_text(cls.render(table[start:])) if h not in hits]
        return hits

    @classmethod
    def of_text(cls, text: str) -> list[str]:
        """the formats that recognise this decoded text (a UTF-16 export, re-encoded as the importers expect)"""
        hits: list[str] = []
        for encoding in cls.ENCODINGS:
            data = text.encode(encoding, errors="replace")[:BankFileImporter.SNIFF_BYTES]
            hits += [h for h in cls.of_bytes(data) if h not in hits]
        return hits

    @staticmethod
    def render(rows: tuple[tuple[str, ...], ...]) -> str:
        """rows as ';'-separated csv lines (quoted only where needed), trailing empty cells dropped"""
        out = io.StringIO()
        writer = csv.writer(out, delimiter=";", quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
        for row in rows:
            cells = [str(c).strip() for c in row]
            while cells and not cells[-1]:
                cells.pop()
            writer.writerow(cells)
        return out.getvalue()

    @staticmethod
    def _fields(line: str) -> tuple[str, ...]:
        try:
            return tuple(BankFileImporter.split_fields(line))
        except csv.Error:       # garbled bytes: no header either
            return ()
