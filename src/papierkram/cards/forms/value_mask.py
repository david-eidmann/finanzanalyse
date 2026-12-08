"""How a form value appears in the output of 'karten formular …' (text and JSON): an IBAN masked like 'karten liste'
('DE14 **** **** **** **47 11'), any other sensitive value (from kontonummer, steuer_id, geburtsdatum, or any value
an IBAN-like field would hold) with all but its last two characters starred. The PDF itself gets the full value."""
from __future__ import annotations

from ...banking.iban import Iban
from ..card_formatter import CardFormatter


class ValueMask:
    SENSITIVE_FIELDS = ("iban", "alte_iban", "kontonummer", "steuer_id", "geburtsdatum", "blz")

    @staticmethod
    def is_iban(text: str | None) -> bool:
        compact = Iban.normalize(text) if text else None
        return bool(compact) and Iban.is_valid(compact)

    @classmethod
    def show(cls, text: str | None, sensitive: bool = False) -> str | None:
        if text is None or text == "":
            return text
        if cls.is_iban(text):
            return CardFormatter.iban(Iban.normalize(text), "maskiert")
        if sensitive:
            keep = text[-2:] if len(text) > 4 else ""
            return "*" * (len(text) - len(keep)) + keep
        return text
