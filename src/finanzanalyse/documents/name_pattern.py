"""One pattern of Gunnar's private name list (PrivateNames): a name or a word sequence whose papers stay
local, e.g. the name of a family member.

Matching, on both sides TextFolding.key (case-free, ä/ö/ü/ß = ae/oe/ue/ss, other accents dropped):
- whole words: a hit must start and end at a word border (a word = letters and digits; '_' counts as a
  border, so 'tom_mueller@…' hits 'Tom'), so 'Tom' does not hit 'Atomstrom' or 'Tomate';
- a run of spaces or punctuation in the pattern matches any run of spaces, punctuation or line ends
  ('Tom Müller' hits 'Tom  Mueller', 'Tom\\nMüller' and 'tom.mueller@…', not 'Müller Tom');
- '*' stands for any letters and digits inside one word (also none), '?' for exactly one
  ('Tom*' hits 'Tom' and 'Tomas', '*mann' hits 'Hoffmann').
A pattern needs at least one letter or digit besides the placeholders (a bare '*' would hit everything)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..core.text_folding import TextFolding
from .documents_error import DocumentsError

WORD, BORDER = r"[^\W_]", r"[\W_]+"


@dataclass(frozen=True)
class NamePattern:
    written: str            # as Gunnar wrote it (shown in lists - never the text it hit)
    origin: str             # einstellungen = settings.toml [privat] nur_lokal, aufruf = the command line
    regex: re.Pattern

    @classmethod
    def of(cls, written: str, origin: str) -> "NamePattern":
        written = (written or "").strip()
        folded = TextFolding.key(written)
        if not re.search(WORD, folded.replace("*", "").replace("?", "")):
            raise DocumentsError(f"Namensmuster {written!r}: braucht mindestens einen Buchstaben oder eine Ziffer "
                                 "(ein Muster nur aus * ? träfe alles)")
        parts = []
        for token in re.findall(r"\*|\?|[^\W_]+|(?:[^\w*?]|_)+", folded):
            if token == "*":
                parts.append(WORD + "*")
            elif token == "?":
                parts.append(WORD)
            elif re.fullmatch(WORD + "+", token):
                parts.append(re.escape(token))
            else:
                parts.append(BORDER)
        return cls(written=written, origin=origin, regex=re.compile(rf"(?<!{WORD}){''.join(parts)}(?!{WORD})"))

    def hits(self, folded: str) -> bool:
        """folded: a text after TextFolding.key"""
        return self.regex.search(folded) is not None
