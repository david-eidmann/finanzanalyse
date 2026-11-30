"""Akte auto-match without the model: a reference on the paper equal to the contract number of an
Akte (contract index, 'papierkram akten sync') adds that Akte. Compared without whitespace and '-./',
case-insensitive, at least MIN_LENGTH characters (short numbers would match by chance)."""
from __future__ import annotations

import re

from ...contracts.repository import ContractRepository
from ...db.database import Database
from .akte_match import AkteMatch


class AkteMatcher:
    MIN_LENGTH = 5
    _NOISE = re.compile(r"[\s\-./]+")

    def __init__(self, db: Database):
        self._numbers: dict[str, list[str]] = {}
        for record in ContractRepository(db).all():
            key = self.normalize(record.contract_number or "")
            if len(key) >= self.MIN_LENGTH:
                self._numbers.setdefault(key, []).append(record.akte_key)

    @classmethod
    def normalize(cls, value: str) -> str:
        return cls._NOISE.sub("", value).casefold()

    def match(self, references) -> list[AkteMatch]:
        found: dict[str, AkteMatch] = {}
        for ref in references:
            for akte in self._numbers.get(self.normalize(ref.wert), ()):
                found.setdefault(akte, AkteMatch(akte, ref))
        return list(found.values())
