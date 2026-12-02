"""One term of Gunnar's protected list (PseudonymTerms) and the regular expression that finds it in the
ORIGINAL text (the placeholder must replace exactly the characters that stood there, so the folding of
NamePattern - which changes lengths - is spelled out as alternatives instead):

- whole words, case-free; a letter matches its accented forms (é = e), ä/ö/ü/ß match ae/oe/ue/ss and back
  ('Müller' finds 'Mueller', 'MÜLLER'; 'Strasse' finds 'Straße');
- a run of spaces or punctuation in the term matches any run of spaces, punctuation or line breaks
  ('Am Weinberg' finds 'Am\\nWeinberg', 'Beispiel-Bau GmbH' finds 'Beispiel Bau GmbH');
- '*' stands for any letters/digits inside one word, '?' for exactly one (as in [privat] nur_lokal);
- genitive: 'Eidmanns', 'Thomas'' and 'Müller's' are found, only the term itself is replaced (the 's'
  stays: '[PERSON-1]s'), so mapping back restores the exact original;
- a term ending in '-straße'/'-strasse' also finds '…str.' and '…strasse' with or without a hyphen.
Each word of a name is meant to be its own term ('Thomas', 'Eidmann'): then 'Eidmann, Thomas', 'T. Eidmann'
and 'thomas.eidmann@' are covered without listing every order."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ...core.text_folding import TextFolding
from .pseudonym_error import PseudonymError

WORD = r"[^\W_]"
BORDER = r"[\W_]+"
_PAIRS = {"ae": "(?:ae|ä|æ)", "oe": "(?:oe|ö|ø|œ)", "ue": "(?:ue|ü)", "ss": "(?:ss|ß)"}
STREET = "strasse"


def _letter_classes() -> dict[str, str]:
    """base letter -> a character class of it and every accented form whose folding is that letter"""
    forms: dict[str, set[str]] = {}
    for code in range(0x00C0, 0x0250):
        ch = chr(code)
        if not ch.isalpha():
            continue
        base = TextFolding.key(ch)
        if len(base) == 1 and base.isascii() and base != ch.lower():
            forms.setdefault(base, set()).add(ch)
    return {b: "[" + re.escape(b) + "".join(re.escape(c) for c in sorted(s)) + "]" for b, s in forms.items()}


_LETTERS = _letter_classes()


@dataclass(frozen=True)
class PseudonymTerm:
    written: str            # as Gunnar wrote it - never shown in a report
    kind: str               # the placeholder kind (Placeholder)
    rank: int               # lower wins an overlap at the same place (list order of the kinds)
    regex: re.Pattern

    @property
    def same(self) -> str:
        """what every match of this term shares (SensitiveSpan.same): the term itself, none with a wildcard"""
        return "" if "*" in self.written or "?" in self.written else self.written

    @classmethod
    def of(cls, written: str, kind: str, rank: int) -> "PseudonymTerm":
        written = unicodedata.normalize("NFC", (written or "").strip())
        folded = TextFolding.key(written)
        if not re.search(WORD, folded.replace("*", "").replace("?", "")):
            raise PseudonymError(f"ein Begriff der Art {kind} in settings.toml: braucht mindestens einen Buchstaben "
                                 "oder eine Ziffer (ein Begriff nur aus * ? träfe alles)")
        parts = []
        tokens = re.findall(r"\*|\?|[^\W_]+|(?:[^\w*?]|_)+", folded)
        for index, token in enumerate(tokens):
            if token == "*":
                parts.append(WORD + "*")
            elif token == "?":
                parts.append(WORD)
            elif re.fullmatch(WORD + "+", token):
                last_word = index == len(tokens) - 1 or not any(re.fullmatch(WORD + "+", t) for t in tokens[index + 1:])
                parts.append(cls._word(token, street=last_word))
            else:
                parts.append(BORDER)
        body = "".join(parts)
        genitive = r"(?=(?:s|['’]s?)?(?![^\W_]))"
        return cls(written=written, kind=kind, rank=rank,
                   regex=re.compile(rf"(?<![^\W_]){body}{genitive}", re.IGNORECASE))

    @classmethod
    def _word(cls, token: str, street: bool) -> str:
        if street and token.endswith(STREET) and len(token) > len(STREET):
            stem = cls._spelled(token[:-len(STREET)])
            return rf"{stem}[\s\-]?str(?:a(?:ss|ß)e|\.)"
        return cls._spelled(token)

    @staticmethod
    def _spelled(token: str) -> str:
        out, i = [], 0
        while i < len(token):
            pair = token[i:i + 2]
            if pair in _PAIRS:
                out.append(_PAIRS[pair])
                i += 2
                continue
            ch = token[i]
            out.append(_LETTERS.get(ch, re.escape(ch)))
            i += 1
        return "".join(out)
