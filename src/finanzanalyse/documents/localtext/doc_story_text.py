"""Turns the raw characters of one Word 97-2003 story (main text, footnotes, headers) into plain text
and the tables in it.

clean(raw) -> (text, tables). Paragraph mark (13) and line break (11) -> line end, page/section break
(12) -> empty line, non-breaking hyphen (30) -> '-', fields 19 code 20 result 21 -> only the result
(nested fields too; a field without result vanishes), every other control character (pictures,
footnote marks, optional hyphen) is dropped. Fields that do not nest properly raise ValueError: the
reader refuses rather than guess what is code and what text.

Tables: every cell ends with the cell mark (7), every row with one more 7 (the row end mark). A row
starts right after the previous row's end, or else at the line in which its first cell mark stands;
line ends inside a cell become spaces. Consecutive rows form one table, rendered as a Markdown table
(MarkdownTable) in place, and handed out as rows for the bank rule's head check. Limit (without the
paragraph properties, which are not read): an EMPTY cell in the middle of a row also gives '7 7' and
therefore ends the row there - the rest of that row becomes a row of its own; and a row whose first
cell holds several paragraphs starts a new table at its last one. Text is not lost by either."""
from __future__ import annotations

import re

from .markdown_table import MarkdownTable


class DocStoryText:
    FIELD_BEGIN, FIELD_SEPARATOR, FIELD_END = "\x13", "\x14", "\x15"
    CELL = "\x07"
    ROW_END = CELL + CELL
    MAP = {"\r": "\n", "\x0b": "\n", "\x0c": "\n\n", "\t": "\t", "\x1e": "-", "\xa0": " ", CELL: CELL}

    @classmethod
    def clean(cls, raw: str) -> tuple[str, list[list[list[str]]]]:
        text = cls._without_fields(raw)
        out: list[str] = []
        tables: list[list[list[str]]] = []
        position, in_table = 0, False
        while (end := text.find(cls.ROW_END, position)) >= 0:
            first_cell = text.find(cls.CELL, position)
            if in_table and "\n" not in text[position:first_cell]:
                start = position
            else:
                if in_table:
                    out.append(f"\n\n{MarkdownTable.render(tables[-1])}\n\n")
                start = max(text.rfind("\n", position, first_cell) + 1, position)
                out.append(text[position:start])
                tables.append([])
                in_table = True
            tables[-1].append([" ".join(cell.split()) for cell in text[start:end + 1].split(cls.CELL)[:-1]])
            position = end + 2
        if in_table:
            out.append(f"\n\n{MarkdownTable.render(tables[-1])}\n\n")
        out.append(text[position:])
        lines = [line.rstrip() for line in "".join(out).replace(cls.CELL, " | ").split("\n")]
        return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip(), tables

    @classmethod
    def _without_fields(cls, raw: str) -> str:
        out: list[str] = []
        fields: list[bool] = []
        in_code = 0
        for char in raw:
            if char == cls.FIELD_BEGIN:
                fields.append(False)
                in_code += 1
            elif char == cls.FIELD_SEPARATOR:
                if not fields or fields[-1]:
                    raise ValueError("Feldtrenner ohne Feldbeginn")
                fields[-1] = True
                in_code -= 1
            elif char == cls.FIELD_END:
                if not fields:
                    raise ValueError("Feldende ohne Feldbeginn")
                in_code -= 0 if fields.pop() else 1
            elif not in_code:
                out.append(cls.MAP.get(char, "") if char < " " or char == "\xa0" else char)
        if fields:
            raise ValueError("Feld ohne Ende")
        return "".join(out)
