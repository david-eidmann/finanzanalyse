"""The one normalisation of a draft's text, used for every hash and every comparison ('speichern' and 'stand').

The text is the decoded body as MessageParser gives it - the mail's header lines are never part of it. Then:
  - Unicode NFC; CRLF/CR -> LF; no-break and other special spaces -> space; invisible marks (BOM, zero-width,
    Unicode isolation marks) removed;
  - paragraphs = blocks between blank lines; inside a paragraph every line break and run of white space
    becomes one space. That undoes Thunderbird's wrapping at 72 columns and format=flowed (soft breaks with a
    trailing space, space-stuffing) - and also treats a hand-made line break inside a paragraph as a space.
Sentences (for the diff) split a paragraph after . ! ? or … followed by white space."""
from __future__ import annotations

import hashlib
import re
import unicodedata


class DraftText:
    BLANK_LINE = re.compile(r"\n[ \t]*\n")
    SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
    SPACES = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2007": " ", "\u2009": " ", "\t": " "})
    INVISIBLE = re.compile("[\ufeff\u200b\u200c\u200d\u2060\u2066\u2067\u2068\u2069]")

    @classmethod
    def paragraphs(cls, text: str) -> list[str]:
        text = unicodedata.normalize("NFC", text or "").replace("\r\n", "\n").replace("\r", "\n")
        text = cls.INVISIBLE.sub("", text.translate(cls.SPACES))
        return [p for p in (" ".join(block.split()) for block in cls.BLANK_LINE.split(text)) if p]

    @classmethod
    def normalize(cls, text: str) -> str:
        return "\n\n".join(cls.paragraphs(text))

    @classmethod
    def sha256(cls, text: str) -> str:
        """hash of the normalised text (what the book stores and compares)"""
        return hashlib.sha256(cls.normalize(text).encode("utf-8")).hexdigest()

    @classmethod
    def sentences(cls, text: str) -> list[str]:
        return [s for p in cls.paragraphs(text) for s in cls.SENTENCE_END.split(p) if s]

    @staticmethod
    def subject_key(subject: str) -> str:
        """how two subjects are compared: white space collapsed, case ignored"""
        return " ".join((subject or "").split()).casefold()
