"""What a MissingProvider gets: the database, the day to judge against and the indexed Akten
(read once, shared by all providers)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from ..db.database import Database
from .akte_record import AkteRecord


@dataclass(frozen=True)
class MissingContext:
    database: Database
    today: dt.date
    akten: tuple[AkteRecord, ...]

    def search_hint(self, record: AkteRecord) -> str:
        """a mail search that probably finds the documents of this Akte"""
        if record.contract_number:
            return f"papierkram mail search --fts '\"{record.contract_number}\"' --type pdf"
        if record.provider:
            return f"papierkram mail search {record.provider.split()[0]} --type pdf"
        return "papierkram mail search --finance --type pdf"
