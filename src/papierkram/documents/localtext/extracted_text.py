"""What a local reader got out of one file.

text: the transcript as Markdown - complete up to LocalTextLimits.MAX_TEXT_CHARS, tables as Markdown
  tables, sheets and slides marked (PartMarkers); ends with one newline; never empty (a file without
  readable text is an error of the reader, not an ExtractedText).
table_heads: for the bank rule - of every table of the file (sheet, csv, table in a text document or
  page) its first rows (at most LocalTextLimits.HEAD_ROWS), each row a tuple of cell texts as read
  (stripped, unformatted). () for a file without tables.
parts: number of sheets or slides; None for a type without parts.
total_chars: length of the full text before it was cut to MAX_TEXT_CHARS (== len(text) when not cut).
notes: German sentences that belong into the sidecar in front of the transcript (LocalTextNotes),
  e.g. that the transcript was cut or that a sheet was left out - what a reader of the sidecar must
  know to not take the transcript for the whole file.
newest_last: the text runs from old to new and its END carries the current state (a mail conversation):
  a header call that cannot see the whole text sees its end (HeaderPrompt). False for every file type.

Built so that a text which is not a file's content at all (later: the body of a mail) can be fed
into the same path: such a source makes its ExtractedText itself and hands it on."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExtractedText:
    text: str
    table_heads: tuple[tuple[tuple[str, ...], ...], ...] = ()
    parts: int | None = None
    total_chars: int = 0
    notes: tuple[str, ...] = ()
    newest_last: bool = False

    def __post_init__(self):
        if not self.text.strip():
            raise ValueError("ExtractedText without text - the reader must raise instead")
        if self.total_chars < len(self.text):
            object.__setattr__(self, "total_chars", len(self.text))

    @property
    def cut(self) -> bool:
        return self.total_chars > len(self.text)
