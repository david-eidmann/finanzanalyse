"""Old Word documents (.doc, Word 97-2003): the text of the main document, then the footnotes, the
headers/footers, the endnotes, the text boxes and the text boxes of the headers/footers (each under a
heading of its own; a text box is a story of its own in the file, not anchored in the text), read through the piece table (DocPieceTable) and
cleaned of control characters and field codes (DocStoryText). Tables become Markdown tables in place,
and the first rows of every table (of every story) go to table_heads for the bank rule. parts = None.
Comments are not written (as in the docx and odf readers: remarks on the paper, not its text); a
document with comments gets a note that says so.

Fail closed: no WordDocument stream, a FIB that is not Word 97 or newer (nFib < 193: Word 6/95 or
older), a piece table or field structure that does not add up -> UnreadableDocumentError with the way
in (save as .docx); an encrypted or obfuscated file -> PasswordProtectedDocumentError."""
from __future__ import annotations

import struct
from pathlib import Path

from .doc_piece_table import DocPieceTable
from .doc_story_text import DocStoryText
from .extracted_text import ExtractedText
from .extracted_text_builder import ExtractedTextBuilder
from .local_text_reader import LocalTextReader
from .ole_compound_file import OleCompoundFile
from .ole_refusal import OleRefusal


class DocReader(LocalTextReader):
    HINT = "in Word als .docx speichern und neu einwerfen"
    MAGIC = 0xA5EC
    WORD_97 = 193
    ENCRYPTED, WHICH_TABLE = 0x0100, 0x0200
    CLX_INDEX = 33
    # The stories in CP order (FibRgLw97 index): main text, footnotes, headers/footers, macro (unused,
    # 0 since Word 97), comments, endnotes, text boxes, text boxes of headers/footers. None: not written.
    STORIES = (("", 3), ("Fußnoten:", 4), ("Kopf- und Fußzeilen:", 5), (None, 6), (None, 7),
               ("Endnoten:", 8), ("Textfelder:", 9), ("Textfelder in Kopf- und Fußzeilen:", 10))
    COMMENTS = 7

    def read(self, path: Path) -> ExtractedText:
        refusal = OleRefusal(path.name, self.HINT)
        ole = OleCompoundFile(path.read_bytes(), refusal)
        if not ole.has("WordDocument"):
            raise refusal.unreadable("kein Word-Dokument (Teil 'WordDocument' fehlt)")
        document = ole.read("WordDocument")
        try:
            identifier, version = struct.unpack_from("<HH", document, 0)
            flags = struct.unpack_from("<H", document, 0x0A)[0]
            if identifier != self.MAGIC:
                raise refusal.unreadable("kein Word-Dokument (Kennung fehlt)")
            if version < self.WORD_97:
                raise refusal.unreadable(f"Word-Format älter als Word 97 (Version {version}) wird nicht gelesen")
            if flags & self.ENCRYPTED:
                raise refusal.password()
            lengths, clx_offset, clx_size = self._fib(document, refusal)
        except struct.error as error:
            raise refusal.unreadable("Datei beschädigt (Dateikopf abgeschnitten)") from error
        table_name = "1Table" if flags & self.WHICH_TABLE else "0Table"
        table = ole.read(table_name)
        if clx_size == 0 or clx_offset + clx_size > len(table):
            raise refusal.unreadable(f"Datei beschädigt (Stücktabelle außerhalb von {table_name})")
        pieces = DocPieceTable(table[clx_offset:clx_offset + clx_size], document, refusal)
        builder = ExtractedTextBuilder(path.name)
        start = 0
        for heading, index in self.STORIES:
            end = start + lengths[index]
            if heading is None:
                start = end
                continue
            try:
                story, tables = DocStoryText.clean(pieces.text(start, end))
            except ValueError as error:
                raise refusal.unreadable(f"Datei beschädigt ({error})") from error
            for rows in tables:
                builder.head(rows)
            if story:
                builder.text(f"{heading}\n\n{story}" if heading else story)
            start = end
        if lengths[self.COMMENTS]:
            builder.note("Kommentare (Anmerkungen am Rand) wurden nicht abgeschrieben.")
        return builder.build(empty="enthält keinen lesbaren Text (nur Bilder?) - als PDF speichern und neu einwerfen")

    def _fib(self, document: bytes, refusal: OleRefusal) -> tuple[tuple[int, ...], int, int]:
        """(the story lengths of FibRgLw97, fcClx, lcbClx)"""
        position = 32
        words = struct.unpack_from("<H", document, position)[0]
        position += 2 + 2 * words
        longs = struct.unpack_from("<H", document, position)[0]
        if longs < 22:
            raise refusal.unreadable("Datei beschädigt (Dateikopf zu kurz)")
        lengths = struct.unpack_from(f"<{longs}i", document, position + 2)
        if any(length < 0 for length in lengths[3:11]):
            raise refusal.unreadable("Datei beschädigt (negative Textlänge)")
        position += 2 + 4 * longs
        pairs = struct.unpack_from("<H", document, position)[0]
        if pairs <= self.CLX_INDEX:
            raise refusal.unreadable("Datei beschädigt (Dateikopf ohne Stücktabelle)")
        clx_offset, clx_size = struct.unpack_from("<II", document, position + 2 + 8 * self.CLX_INDEX)
        return lengths, clx_offset, clx_size
