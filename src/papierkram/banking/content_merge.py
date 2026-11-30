"""How the content of a second source is combined with a stored booking (docs/banking.md, "Rang und
Vorrang"): a better source replaces, a weaker one only fills empty fields. Used by the import and by
'papierkram booking merge'."""
from __future__ import annotations

from typing import Mapping


class ContentMerge:
    # a value pair that is only taken over together (CHECK: never both set)
    VALUE_DATE_FIELDS = ("value_date", "value_date_raw")

    @classmethod
    def takeover(cls, existing: Mapping, content: Mapping) -> dict:
        """a better source: its values replace the stored ones; where it has none, the old value stays"""
        changes = {k: v for k, v in content.items()
                   if k not in cls.VALUE_DATE_FIELDS and not cls.empty(v) and v != existing[k]}
        if any(content[k] is not None for k in cls.VALUE_DATE_FIELDS):
            changes.update({k: content[k] for k in cls.VALUE_DATE_FIELDS if content[k] != existing[k]})
        return changes

    @classmethod
    def gaps(cls, existing: Mapping, content: Mapping) -> dict:
        """a weaker source only fills fields the stored booking does not have"""
        changes = {k: v for k, v in content.items()
                   if k not in cls.VALUE_DATE_FIELDS and cls.empty(existing[k]) and not cls.empty(v)}
        if all(existing[k] is None for k in cls.VALUE_DATE_FIELDS):
            changes.update({k: content[k] for k in cls.VALUE_DATE_FIELDS if content[k] is not None})
        return changes

    @staticmethod
    def empty(value) -> bool:
        return value is None or value == ""
