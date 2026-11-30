"""A mail subject without its reply/forward prefixes ('Re:', 'AW:', 'WG: Fwd[2]:' ...) and the test
whether it is a reply or forward. The prefix grammar is the study's (kinds.py), not a selection rule."""
from __future__ import annotations

import re


class SubjectLine:
    PREFIX = re.compile(r"^\s*((re|aw|wg|fw|fwd|antw|wtr|betreff)\s*(\[\d+\])?\s*:\s*)+", re.I)
    REPLY = re.compile(r"^\s*(re|aw|wg|fw|fwd|antw|wtr)\s*(\[\d+\])?\s*:", re.I)

    def __init__(self, subject: str | None):
        self.raw = subject or ""

    @property
    def bare(self) -> str:
        """the subject without prefixes, stripped"""
        return self.PREFIX.sub("", self.raw).strip()

    @property
    def key(self) -> str:
        """the bare subject casefolded (the subject part of a conversation key)"""
        return self.bare.casefold()

    FORWARD = re.compile(r"(?<![a-z])(wg|fw|fwd|wtr)\s*(\[\d+\])?\s*:", re.I)

    @property
    def is_forward(self) -> bool:
        """one of its prefixes is a forward (WG:, Fw:, Fwd:, Wtr:), also behind a reply prefix"""
        prefix = self.PREFIX.match(self.raw)
        return bool(prefix and self.FORWARD.search(prefix.group(0)))

    @property
    def is_reply(self) -> bool:
        """starts with a reply or forward prefix"""
        return bool(self.REPLY.match(self.raw))
