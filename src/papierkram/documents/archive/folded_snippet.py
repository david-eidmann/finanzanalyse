"""The search excerpt in the words of the document. The full-text index holds a folded copy of the
text ('Mueller' for 'Müller', column 'folded') so that either spelling finds it; when a search hits
only that copy, SQLite cuts the excerpt from it - and Gunnar would read 'Mueller', which is not on the
paper. restore() maps such an excerpt back onto the original text, highlights included; parts()
gives the same excerpt as (text, highlighted) pieces for the local web page.

The text columns of document_fts and how they are joined for folding live here as well, so the index
(ArchiveIndexTables) and the search (ArchiveRepository.fts) fold the very same text."""
from __future__ import annotations

from ...core.text_folding import TextFolding
from ..transcription.page_markers import PageMarkers


class FoldedSnippet:
    TEXT_COLUMNS = ("title", "sender", "summary", "tags", "refs", "body")
    # markers SQLite puts into the raw excerpt; never in a document text (control characters)
    OPEN, CLOSE, ELLIPSIS = "\x02", "\x03", "\x1f"
    SHOWN = {OPEN: "[", CLOSE: "]", ELLIPSIS: "…"}
    # the same markers inside an excerpt being built: 1-tuples holding how they are shown - never a
    # str, so never confused with document text
    _OPEN, _CLOSE, _ELLIPSIS = ("[",), ("]",), ("…",)

    @staticmethod
    def joined(columns) -> str:
        """the text the folded column is made of"""
        return "\n".join(c or "" for c in columns)

    @classmethod
    def restore(cls, raw: str, original: str) -> str:
        """the excerpt for Gunnar: raw is SQLite's snippet() with OPEN/CLOSE/ELLIPSIS, original the
        joined text columns of the same row; highlights shown as [ ]"""
        return "".join(t if isinstance(t, str) else t[0] for t in cls._tokens(raw, original))

    @classmethod
    def parts(cls, raw: str, original: str) -> tuple[tuple[str, bool], ...]:
        """the same excerpt as (text, highlighted) pieces, without markup (for a page that must not
        parse brackets out of a text that may contain brackets); '…' is plain text, empty pieces dropped.
        Unlike restore() (the CLI shows the text as it is) the pieces leave out the transcript's page
        markers ('<!-- Seite 2 -->'), also one cut off at either end of the excerpt."""
        result: list[list] = []
        hit = False
        for t in cls._tokens(raw, original):
            if t is cls._OPEN:
                hit = True
                result.append(["", True])
            elif t is cls._CLOSE:
                hit = False
            else:
                text = t if isinstance(t, str) else t[0]
                if hit or (result and not result[-1][1]):
                    result[-1][0] += text
                else:
                    result.append([text, False])
        return cls._without_page_markers(result, raw, original)

    @classmethod
    def _without_page_markers(cls, pieces: list[list], raw: str, original: str) -> tuple[tuple[str, bool], ...]:
        """pieces without the characters of page markers: found in the original around the excerpt, so
        that a marker the excerpt cuts in half ('Seite 2 -->' at its start) is recognised as well; when the
        excerpt cannot be placed in the original, the whole markers inside it"""
        joined = "".join(text for text, _ in pieces)
        lead = 1 if raw.startswith(cls.ELLIPSIS) else 0
        trail = 1 if raw.endswith(cls.ELLIPSIS) and len(raw) > 1 else 0
        core = joined[lead:len(joined) - trail]
        at = original.find(core) if core else -1
        if at >= 0:
            window = 200        # longer than any marker: one that overlaps the excerpt starts inside the window
            cut = [(max(m.start(), at) - at + lead, min(m.end(), at + len(core)) - at + lead)
                   for m in PageMarkers.PATTERN.finditer(original, max(0, at - window), at + len(core) + window)
                   if m.start() < at + len(core) and m.end() > at]
        else:
            cut = [m.span() for m in PageMarkers.PATTERN.finditer(joined)]
        if not cut:
            return tuple((text, flag) for text, flag in pieces if text)
        result: list[list] = []
        start = 0
        for text, flag in pieces:
            kept = "".join(c for i, c in enumerate(text, start) if not any(a <= i < b for a, b in cut))
            start += len(text)
            if not kept:
                continue
            if result and not flag and not result[-1][1]:   # the plain text around a removed highlight
                result[-1][0] += kept
            else:
                result.append([kept, flag])
        return tuple((text, flag) for text, flag in result)

    @classmethod
    def _tokens(cls, raw: str, original: str) -> list:
        """the excerpt as text pieces (str) and markers (_OPEN, _CLOSE, _ELLIPSIS) - restore() and
        parts() are both made from these"""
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
            return cls._raw_tokens(raw)             # cut from an original column already
        folded, index = cls._fold_map(original)
        pos = folded.find(text)
        if pos < 0:
            return cls._raw_tokens(raw)
        first, last = index[pos], index[pos + len(text) - 1] + 1
        inserts = []
        for a, b in marks:
            if b > a:
                inserts += [(index[pos + a], "["), (index[pos + b - 1] + 1, "]")]
        out, at = [], first
        for where, mark in sorted(inserts, key=lambda x: (x[0], x[1] == "[")):
            out += [original[at:where], cls._OPEN if mark == "[" else cls._CLOSE]
            at = where
        out.append(original[at:last])
        return ([cls._ELLIPSIS] if lead else []) + out + ([cls._ELLIPSIS] if trail else [])

    @classmethod
    def _raw_tokens(cls, raw: str) -> list:
        """SQLite's excerpt as it is (its markers as markers)"""
        markers = {cls.OPEN: cls._OPEN, cls.CLOSE: cls._CLOSE, cls.ELLIPSIS: cls._ELLIPSIS}
        return [markers.get(c, c) for c in raw]

    @staticmethod
    def _fold_map(original: str) -> tuple[str, list[int]]:
        """the folded text, char by char, and for each folded character its index in the original"""
        parts, index = [], []
        for i, c in enumerate(original):
            piece = TextFolding.fold(c)
            parts.append(piece)
            index += [i] * len(piece)
        return "".join(parts), index
