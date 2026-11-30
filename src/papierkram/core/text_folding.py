"""The one folding of German (and other Latin) spellings for comparisons: 'Müller' = 'Mueller',
'Straße' = 'Strasse', 'Gärtnerei' = 'Gaertnerei', 'Café' = 'Cafe'.

fold(): NFKC, then the letters that have a conventional transliteration are replaced (ä/ö/ü -> ae/oe/ue,
ß -> ss, æ -> ae, œ -> oe, ø -> oe, ł -> l, ı -> i, đ -> d, þ -> th; case kept: 'Ä' -> 'Ae'), then every
other diacritic is dropped (NFKD without combining marks). Case is kept, so a folded text still
reads well (search snippets); key() is the case-free form. Used by the tag key and by the full-text
search of the document archive - nowhere else is folded on its own."""
from __future__ import annotations

import unicodedata


class TextFolding:
    _LETTERS = {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "æ": "ae", "œ": "oe", "ø": "oe",
                "ł": "l", "ı": "i", "đ": "d", "þ": "th", "ð": "d"}
    _TABLE = str.maketrans({**_LETTERS,
                            **{k.upper(): v.capitalize() for k, v in _LETTERS.items() if k not in "ßı"},
                            "ẞ": "SS", "İ": "I"})

    @classmethod
    def fold(cls, text: str) -> str:
        s = unicodedata.normalize("NFKC", str(text)).translate(cls._TABLE)
        s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
        return unicodedata.normalize("NFC", s)

    @classmethod
    def key(cls, text: str) -> str:
        """fold() without case: 'Müller' -> 'mueller'"""
        return cls.fold(cls.fold(text).casefold())
