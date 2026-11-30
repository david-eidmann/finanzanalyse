"""The sender of a document folded for comparison: TextFolding.key, words only, legal forms and
connectors dropped ('Beispiel Versicherung AG' = 'Beispiel-Versicherung'). Two senders match when
the keys are equal or one is a run of whole words of the other ('Beispiel' in 'Beispiel Service')."""
from __future__ import annotations

import re

from ...core.text_folding import TextFolding


class SenderKey:
    LEGAL_FORMS = frozenset({
        "gmbh", "mbh", "ag", "kg", "kgaa", "ohg", "gbr", "se", "ug", "eg", "ev", "e", "v", "co", "und",
        "haftungsbeschraenkt", "ltd", "inc", "llc", "plc", "sa", "sarl", "bv", "nv", "gesellschaft"})
    _WORD = re.compile(r"[^\W_]+")

    @classmethod
    def of(cls, sender: str) -> str:
        words = cls._WORD.findall(TextFolding.key(sender or ""))
        return " ".join(w for w in words if w not in cls.LEGAL_FORMS)

    @staticmethod
    def matches(a: str, b: str) -> bool:
        """a and b are keys (of()); an empty key matches nothing"""
        if not a or not b:
            return False
        return a == b or f" {a} " in f" {b} " or f" {b} " in f" {a} "
