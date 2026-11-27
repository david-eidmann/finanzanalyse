"""Comparison form and display form of the names banks put into the counterparty field.

normalize(): lower case, umlauts and ß folded (ä/ae/a -> a, ß/ss -> s, so that 'Groß'/'Gross'/'Gros'
meet), legal forms and card-terminal noise removed ('VIELEN DANK', 'SAGT DANKE', '//CITY/DE',
'/street/city/DE', 'GIR 69066867', 'FIL. 17', store and terminal numbers, addresses after a run of
blanks). display(): the same noise removed, legal forms kept, a human spelling in title case.

Export damage: some exports replace umlauts and ß by U+FFFD. normalize() drops that character;
damage_pattern() gives a regular expression over normalised names that the damaged name may stand for
(the resolver uses it to find the intact spelling among the other names)."""
from __future__ import annotations

import re
import unicodedata

_DAMAGE = "�"
_MARK = "\x00"                       # internal stand-in for a damaged character while normalising

_ATM = re.compile(r"^GA NR\d+ BLZ\d+.*$", re.IGNORECASE)
_ADDRESS_GAP = re.compile(r"\s{5,}")
_CARD_LOCATION = re.compile(r"/[^/]*/\s*[A-Z]{2,3}(?:/\d)?\s*$")     # .../city/DE  or  .../city/IT/1
_NOISE = [re.compile(p, re.IGNORECASE) for p in (
    r"\bvielen dank\b", r"\bsagt danke\b\.?", r"\bdankt f(?:ue|ü|u)r ihren kauf\b\.?", r"\bdankt\b",
    r"\bdanken\b", r"\bdanke\s*,?\s*ihr\b", r"\bdanke\b",
    r"\bGIR\s*\d+", r"\bFIL\.?\s*\d+", r"\bNR\d+\b", r"\bBLZ\d+\b")]
_LEGAL = re.compile(r"(?<![\w.])(?:" + "|".join((
    r"gmbh\s*(?:&|\.|\+|u\.?|und)?\s*co\.?\s*(?:kgaa|kg|ohg)",
    r"(?:ag|se|ug|gmbh)\s*(?:&|\.|\+|u\.?|und)\s*co\.?(?:\s*(?:kgaa|kg|ohg))?",
    r"s\.?\s*a\.?\s*r\.?\s*l\.?", r"s\.?\s*c\.?\s*a\.?", r"s\.?\s*p\.?\s*a\.?", r"s\.?\s*a\.?\s*s\.?",
    r"e\.\s*v\.?", r"e\.?\s*g\.", r"ev", r"eg", r"gmbh", r"gmb", r"gm", r"mbh", r"ag", r"kgaa", r"kg", r"ohg",
    r"gbr", r"gdbr", r"ug", r"\(?haftungsbeschr\w*\)?", r"se", r"ltd\.?", r"limited", r"inc\.?",
    r"llc", r"plc", r"b\.?v\.?", r"n\.?v\.?", r"ab", r"sa", r"srl", r"sarl", r"sas", r"spa", r"et\s+cie",
    r"co\.?", r"cie\.?")) + r")(?![\w])", re.IGNORECASE)
_LEGAL_END = re.compile(r"(?<![\w.])(?:gmbh(?:\s*(?:&|\+|u\.?|und)\s*co\.?\s*(?:kgaa|kg|ohg))?|ag|ug|kgaa|kg|ohg|gbr|gdbr|"
                        r"mbh|e\.\s?v\.|s\.\s?a\.\s?r\.\s?l\.)(?![\w])\)?", re.IGNORECASE)
_CONNECTORS = {"u", "und", "et", "and"}
_FOLD = str.maketrans({"ß": "s", "æ": "a", "ø": "o", "ð": "d", "þ": "th", "ł": "l"})
_LEGAL_CASE = {"gmbh": "GmbH", "ag": "AG", "kg": "KG", "se": "SE", "ug": "UG", "gbr": "GbR", "gdbr": "GdbR",
               "ohg": "OHG", "kgaa": "KGaA", "mbh": "mbH", "e.v.": "e.V.", "co.": "Co.", "ltd.": "Ltd.",
               "eg": "eG", "dr.": "Dr."}


class NameNormalizer:
    def normalize(self, raw: str) -> str:
        """comparison form, e.g. 'VIELEN DANK EDEKA RICHTER//GROSS-UMSTA/DE' -> 'edeka richter'"""
        return self._normalize(raw).replace(_MARK, "")

    def damage_pattern(self, raw: str) -> re.Pattern | None:
        """for a name with U+FFFD: the normalised names it may stand for (one letter there or none)"""
        if _DAMAGE not in (raw or ""):
            return None
        text = self._normalize(raw)
        return re.compile("^" + "[a-z]?".join(re.escape(part) for part in text.split(_MARK)) + "$")

    def legal_form_end(self, text: str, max_words: int) -> int | None:
        """where the first unambiguous legal form (GmbH, AG, UG, KG, GbR, e.V. ...) ends, if it stands
        after at least one word and among the first max_words words: the end of a company name that
        runs on into other text (a purpose); None otherwise"""
        found = _LEGAL_END.search(text or "")
        if found is None:
            return None
        words_before = len(text[:found.start()].split())
        return found.end() if 1 <= words_before < max_words else None

    def display(self, raw: str) -> str:
        """a clean human spelling, e.g. 'SCHAEFER DEIN BAECKER//Darmstadt/DE' -> 'Schaefer Dein Baecker'"""
        text = self._strip_noise(raw)
        text = re.sub(r"(?<=\w) \. (?=\w)", " & ", text)               # PayPal writes '&' as ' . '
        text = " ".join(t for t in text.split() if not t.isdigit())
        text = text.strip(" ,;:/-+&*").lstrip(".")
        if not text:
            return (raw or "").strip()
        has_lower, has_upper = any(c.islower() for c in text), any(c.isupper() for c in text)
        words = text.split(" ")
        if has_lower and has_upper:
            words = [self._title(w) if w.isupper() and sum(c.isalpha() for c in w) >= 5 else w for w in words]
        else:
            words = [self._title(w) for w in words]
        return " ".join(_LEGAL_CASE.get(w.lower(), w) for w in words)

    # --- internals -------------------------------------------------------------------------------

    def _normalize(self, raw: str) -> str:
        text = self._strip_noise(raw).lower().replace(_DAMAGE, _MARK)
        text = self._fold(text)
        text = _LEGAL.sub(" ", text)
        text = re.sub(r"[^a-z0-9" + _MARK + r"]+", " ", text)
        tokens = [t for t in text.split() if not t.isdigit() and t not in _CONNECTORS]
        result = " ".join(tokens)
        if not result.replace(_MARK, ""):                             # nothing but noise: keep the bare text
            result = " ".join(re.sub(r"[^a-z0-9]+", " ", self._fold((raw or "").lower())).split())
        return result

    @staticmethod
    def _strip_noise(raw: str) -> str:
        text = (raw or "").strip()
        if _ATM.match(text):
            return "Geldautomat"
        text = _ADDRESS_GAP.split(text)[0]
        if _CARD_LOCATION.search(text):
            head = text.split("/")[0].strip()
            if re.search(r"[^\W\d_]", head):
                text = head
        for pattern in _NOISE:
            text = pattern.sub(" ", text)
        return " ".join(text.split())

    @staticmethod
    def _fold(text: str) -> str:
        """umlauts and accents to the base letter, ae/oe/ue -> a/o/u, ss -> s"""
        text = text.translate(_FOLD)
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
        text = re.sub(r"([aou])e", r"\1", text)
        return re.sub(r"s+", "s", text)

    @staticmethod
    def _title(word: str) -> str:
        return "-".join(p[:1].upper() + p[1:].lower() for p in word.split("-"))
