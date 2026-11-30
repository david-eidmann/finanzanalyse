"""CSV tables: one Markdown table, first row = header.

Rules: decoding by TextDecoding (UTF-16 BOM, UTF-8, else Windows-1252); the delimiter is the one of
';', ',', tab, '|' that gives the most rows with the same column count (more than 1) over the first 20
non-empty lines, parsed quote-aware; with none the file is plain lines. Quoted line breaks stay inside
their cell. parts = None; table_heads = the first rows."""
from __future__ import annotations

import csv
import io
from collections import Counter
from pathlib import Path

from ..transcription.errors import UnreadableDocumentError
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .text_decoding import TextDecoding


class CsvReader(LocalTextReader):
    DELIMITERS = (";", ",", "\t", "|")
    SAMPLE_LINES = 20

    def read(self, path: Path) -> ExtractedText:
        data = path.read_bytes()
        TextDecoding.require_text(data, path.name)
        text = TextDecoding.decode(data)
        builder = ExtractedTextBuilder(path.name)
        delimiter = self._delimiter(text)
        if delimiter is None:
            builder.text(text)
        else:
            try:
                builder.table(list(csv.reader(io.StringIO(text), delimiter=delimiter)))
            except csv.Error as e:
                raise UnreadableDocumentError(f"{path.name}: CSV nicht lesbar ({e})") from None
        return builder.build()

    def _delimiter(self, text: str) -> str | None:
        sample = [line for line in text.split("\n") if line.strip()][:self.SAMPLE_LINES]
        best, best_score = None, (0, 0)
        for delimiter in self.DELIMITERS:
            try:
                counts = Counter(len(row) for row in csv.reader(sample, delimiter=delimiter))
            except csv.Error:
                continue
            columns, rows = max(counts.items(), key=lambda item: (item[1], item[0]), default=(0, 0))
            if columns > 1 and (rows, columns) > best_score:
                best, best_score = delimiter, (rows, columns)
        return best
