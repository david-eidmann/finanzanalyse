"""One known field of a card: its name, what kind of value it holds and how such a value is checked and
normalised (the same rule for a file Gunnar edited and for 'karten neu/setzen').

Kinds: text, date (stored as a TOML date; 'JJJJ-MM-TT' or 'TT.MM.JJJJ' accepted), iban (mod 97, stored without
spaces), iban_list, bic, digits (length range, spaces dropped), list (texts), kuerzel, kuerzel_list, choice, mail.
normalize() raises ValueError with a German message about the value; CardValidator adds file and field."""
from __future__ import annotations

import dataclasses
import datetime
import re

from ..banking.iban import Iban


@dataclasses.dataclass(frozen=True)
class CardField:
    KUERZEL = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")
    _BIC = re.compile(r"^[A-Z]{4}[A-Z]{2}[A-Z0-9]{2}(?:[A-Z0-9]{3})?$")
    _GERMAN_DATE = re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$")
    LIST_KINDS = ("iban_list", "list", "kuerzel_list")

    name: str
    kind: str
    help: str
    choices: tuple[str, ...] = ()
    digits: tuple[int, int] = (1, 34)

    @property
    def is_list(self) -> bool:
        return self.kind in self.LIST_KINDS

    def normalize(self, value):
        """the stored form of value; None for an empty value (the field is then left out)"""
        if self.is_list:
            items = value if isinstance(value, list) else [value]
            out = []
            for item in items:
                one = self._single(self.kind.removesuffix("_list") if self.kind != "list" else "text", item)
                if one is not None and one not in out:
                    out.append(one)
            return out or None
        return self._single(self.kind, value)

    def _single(self, kind: str, value):
        if kind == "date":
            return self._date(value)
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            raise ValueError(f"{value!r} ist kein Text")
        text = str(value).strip()
        if not text:
            return None
        if kind == "text":
            return text
        if kind == "kuerzel":
            if not self.KUERZEL.match(text):
                raise ValueError(f"{text!r} ist kein gültiges Kürzel (Kleinbuchstaben a-z, Ziffern, '_', "
                                 "höchstens 40 Zeichen, erstes Zeichen kein '_')")
            return text
        if kind == "iban":
            iban = Iban.normalize(text)
            if not Iban.is_valid(iban):
                raise ValueError(f"IBAN {text!r} ist ungültig (Form oder Prüfsumme)")
            return iban
        if kind == "bic":
            bic = re.sub(r"\s+", "", text).upper()
            if not self._BIC.match(bic):
                raise ValueError(f"BIC {text!r} hat nicht die Form AAAABBCC oder AAAABBCCDDD")
            return bic
        if kind == "digits":
            digits = re.sub(r"\s+", "", text)
            low, high = self.digits
            if not digits.isdigit() or not low <= len(digits) <= high:
                size = f"{low}" if low == high else f"{low} bis {high}"
                raise ValueError(f"{text!r}: erwartet {size} Ziffern")
            return digits
        if kind == "choice":
            if text.casefold() not in self.choices:
                raise ValueError(f"{text!r} ist nicht erlaubt (erlaubt: {', '.join(self.choices)})")
            return text.casefold()
        if kind == "mail":
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
                raise ValueError(f"{text!r} ist keine Mail-Adresse")
            return text
        raise AssertionError(f"unknown field kind {kind!r}")

    def _date(self, value) -> datetime.date | None:
        if isinstance(value, datetime.datetime) or isinstance(value, bool):
            raise ValueError(f"{value!r} ist kein Datum (nur Tag, ohne Uhrzeit)")
        if isinstance(value, datetime.date):
            return value
        if not isinstance(value, str):
            raise ValueError(f"{value!r} ist kein Datum")
        text = value.strip()
        if not text:
            return None
        german = self._GERMAN_DATE.match(text)
        try:
            if german:
                return datetime.date(int(german.group(3)), int(german.group(2)), int(german.group(1)))
            return datetime.date.fromisoformat(text)
        except ValueError:
            raise ValueError(f"{text!r} ist kein Datum (JJJJ-MM-TT oder TT.MM.JJJJ)") from None
