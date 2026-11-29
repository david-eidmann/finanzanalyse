"""The search excerpt in the words of the document. The full-text index holds a folded copy of the
text ('Mueller' for 'Müller', column 'folded') so that either spelling finds it; when a search hits
only that copy, SQLite cuts the excerpt from it - and Gunnar would read 'Mueller', which is not on the
paper. restore() maps such an excerpt back onto the original text, highlights included.

The text columns of document_fts and how they are joined for folding live here as well, so the index
(ArchiveIndexTables) and the search (ArchiveRepository.fts) fold the very same text."""
from __future__ import annotations

from ...core.text_folding import TextFolding


class FoldedSnippet:
    TEXT_COLUMNS = ("title", "sender", "summary", "tags", "refs", "body")
    # markers SQLite puts into the raw excerpt; never in a document text (control characters)
    OPEN, CLOSE, ELLIPSIS = "\x02", "\x03", "\x1f"
    SHOWN = {OPEN: "[", CLOSE: "]", ELLIPSIS: "…"}

    @staticmethod
    def joined(columns) -> str:
        """the text the folded column is made of"""
        return "\n".join(c or "" for c in columns)

    @classmethod
    def restore(cls, raw: str, original: str) -> str:
        """the excerpt for Gunnar: raw is SQLite's snippet() with OPEN/CLOSE/ELLIPSIS, original the
        joined text columns of the same row"""
        lead, trail = raw.startswith(cls.ELLIPSIS), raw.endswith(cls.ELLIPSIS) and len(raw) > 1
        core = raw[1 if lead else 0:len(raw) - 1 if trail else len(raw)]
        plain, marks, start = [], [], 0
        for c in core:
            if c == cls.OPEN:
                start = len(plain)
            elif c == cls.CLOSE:
                marks.append((start, len(plain)))
            else:
                plain.append(c)
        text = "".join(plain)
        if not text or text in original:
            return cls._shown(raw)                  # cut from an original column already
        folded, index = cls._fold_map(original)
        pos = folded.find(text)
        if pos < 0:
            return cls._shown(raw)
        first, last = index[pos], index[pos + len(text) - 1] + 1
        inserts = []
        for a, b in marks:
            if b > a:
                inserts += [(index[pos + a], "["), (index[pos + b - 1] + 1, "]")]
        out, at = [], first
        for where, mark in sorted(inserts, key=lambda x: (x[0], x[1] == "[")):
            out += [original[at:where], mark]
            at = where
        out.append(original[at:last])
        return ("…" if lead else "") + "".join(out) + ("…" if trail else "")

    @classmethod
    def _shown(cls, raw: str) -> str:
        return "".join(cls.SHOWN.get(c, c) for c in raw)

    @staticmethod
    def _fold_map(original: str) -> tuple[str, list[int]]:
        """the folded text, char by char, and for each folded character its index in the original"""
        parts, index = [], []
        for i, c in enumerate(original):
            piece = TextFolding.fold(c)
            parts.append(piece)
            index += [i] * len(piece)
        return "".join(parts), index
