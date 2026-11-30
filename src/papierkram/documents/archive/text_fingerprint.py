"""Fingerprint of the LOCAL text layer of an original ('textabdruck' in the sidecar): two files with
the same fingerprint carry the same text, even when PDF writers broke lines, spaced hyphens or
numbered pages differently.

Normalisation: page markers (PageMarkers) and the filler of an empty page removed, NFKC, casefold,
every whitespace run removed entirely. Fewer than MIN_CHARS characters left: no fingerprint ("") -
too little text to prove that two files are the same paper. Else the sha256 hex of the UTF-8 bytes."""
from __future__ import annotations

import hashlib
import re
import unicodedata

from ..transcription.local_text_extractor import LocalTextExtractor
from ..transcription.page_markers import PageMarkers


class TextFingerprint:
    MIN_CHARS = 200
    EMPTY_PAGE = LocalTextExtractor.EMPTY_PAGE
    _WHITESPACE = re.compile(r"\s+")

    @classmethod
    def of(cls, local_text: str | None) -> str:
        """local_text as LocalTextExtractor returns it (None: no text layer) -> 64 hex or \"\""""
        if not local_text:
            return ""
        text = PageMarkers.PATTERN.sub("", local_text).replace(cls.EMPTY_PAGE, "")
        text = cls._WHITESPACE.sub("", unicodedata.normalize("NFKC", text).casefold())
        if len(text) < cls.MIN_CHARS:
            return ""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
