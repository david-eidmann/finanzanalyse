"""Strict reading of a record dict from disk: exactly the expected keys, else ValueError naming the record."""
from __future__ import annotations


class RecordFields:
    @staticmethod
    def check(data: dict, fields: tuple[str, ...], name: str) -> dict:
        if not isinstance(data, dict):
            raise ValueError(f"{name}: kein Objekt, sondern {type(data).__name__}")
        missing = [f for f in fields if f not in data]
        extra = sorted(set(data) - set(fields))
        if missing or extra:
            raise ValueError(f"{name}: fehlende Felder {missing}, unbekannte Felder {extra}")
        return data
