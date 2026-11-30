"""Removes from a mail of a conversation the text that stands literally in an EARLIER mail of the same
conversation (the quoted history under a reply) - one rule, safe by construction.

Use: for each mail in order, cut(lines) -> how many lines at the start stay; then add(body) with the
mail's complete, unstripped body, so it counts as 'further up' for the mails after it.

Normal form of a line: leading quote marks and blanks ('> > ', '>>') removed, then every whitespace
character removed; a line that is empty then is blank (neutral). An earlier body is kept as its non-blank
lines in normal form.

THE RULE: a run is a stretch of lines at the END of the mail (from some non-blank line to the last line).
It is dropped only when, as a whole, it is one contiguous span of ONE earlier mail's body: the
concatenation of its non-blank lines in normal form occurs in the concatenation of that body's non-blank
lines in normal form, beginning at a line start and ending at a line end there. Line breaks and blanks
may differ (a re-wrapped quote matches), a fragment of a longer line never does: a short final 'Wir
übernehmen die Kosten' is not the beginning of an earlier 'Wir übernehmen die Kosten nur, wenn ...'. Of
the runs that match, the longest is taken; it is dropped only with at least MIN_RUN_LINES non-blank lines
and MIN_RUN_CHARS characters in normal form; otherwise nothing is dropped.

So text stays whenever it is not provably printed further up: a forwarded mail, a quote of a mail that
is not in the document, an inline answer below a quote (the run stops at the answer), a quote that a
mail program changed, the first mail. Every dropped run is such a span of an earlier mail - the
invariant the tests check.

Left out on purpose: a second pass for a repeated signature above an attribution line ('Am ... schrieb
...:', '-----Ursprüngliche Nachricht-----'). The attribution line is in no earlier mail and stays, and a
signature is far below MIN_RUN_CHARS, so it could be dropped only with a weaker rule."""
from __future__ import annotations

import re


class RepeatedTextStripper:
    MIN_RUN_LINES = 3
    MIN_RUN_CHARS = 200
    QUOTE = re.compile(r"^[\s>]*")
    SPACE = re.compile(r"\s+")

    def __init__(self):
        self._earlier: list[tuple[str, frozenset[int], frozenset[int]]] = []   # text, line starts, line ends

    @classmethod
    def normal(cls, line: str) -> str:
        return cls.SPACE.sub("", cls.QUOTE.sub("", line))

    def add(self, body: str) -> None:
        """a mail's complete body: from now on 'further up' for the mails that follow"""
        starts, ends, text = set(), set(), ""
        for line in body.split("\n"):
            normal = self.normal(line)
            if normal:
                starts.add(len(text))
                text += normal
                ends.add(len(text))
        self._earlier.append((text, frozenset(starts), frozenset(ends)))

    def cut(self, lines: list[str]) -> int:
        """the number of lines at the start of `lines` that stay (len(lines): nothing is dropped)"""
        normals = [self.normal(line) for line in lines]
        filled = [i for i, n in enumerate(normals) if n]
        # the earliest start a match can have: a longer run contains every shorter one as a substring,
        # so the search stops at the first run that is in no earlier body even as a plain substring
        first, needle = len(filled), ""
        while first > 0:
            candidate = normals[filled[first - 1]] + needle
            if not any(candidate in text for text, _, _ in self._earlier):
                break
            first, needle = first - 1, candidate
        for position in range(first, len(filled)):
            run = [normals[i] for i in filled[position:]]
            joined = "".join(run)
            if len(run) < self.MIN_RUN_LINES or len(joined) < self.MIN_RUN_CHARS:
                break                                     # every later run is shorter still
            if any(self._spans(joined, *earlier) for earlier in self._earlier):
                return filled[position]
        return len(lines)

    @staticmethod
    def _spans(needle: str, text: str, starts: frozenset[int], ends: frozenset[int]) -> bool:
        """needle occurs in text from a line start to a line end"""
        at = text.find(needle)
        while at >= 0:
            if at in starts and at + len(needle) in ends:
                return True
            at = text.find(needle, at + 1)
        return False
