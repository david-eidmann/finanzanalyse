"""Writes the list 'nicht aufgenommen' (document_not_filed) at the end of a run, in ONE transaction:

- every entry of the run is upserted by its source key: first_seen kept, last_seen today, reason,
  sha256, size, name and place overwritten; tries + 1 only for a real run (a preview does not count);
- the sources the run saw archived (stored, already known, stored as a version: archived_keys) are
  removed;
- every row whose sha256 is in the archive index (document) is removed - it got in by another way.

Never by a place of discovery alone (a mail place can name two attachments of the same name): a row
without sha256 whose place got in is only hidden by NotFiledListing, under its stricter rule.

The entries of one call are unique by key (the last one wins). Called at the end of an intake or mail
run; the caller holds the archive run lock."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ..archive.provenance import Provenance
from .not_filed_entry import NotFiledEntry


class NotFiledList:
    TABLE = "document_not_filed"
    _PLACE = ("origin_kind", *Provenance.COLUMNS[1:])      # Provenance.columns() with the art as origin_kind
    _COLUMNS = ("source_key", "sha256", "name", "size_bytes", "file_type", "kind", "reason", "reason_text",
                *_PLACE, "first_seen", "last_seen", "tries")
    _OVERWRITTEN = ("sha256", "name", "size_bytes", "file_type", "kind", "reason", "reason_text", *_PLACE,
                    "last_seen")

    def __init__(self, database):
        self.db = database

    def record(self, entries: Iterable[NotFiledEntry], archived_keys: Iterable[str], real_run: bool,
               today: dt.date) -> None:
        unique = {e.source_key: e for e in entries}
        marks = ", ".join("?" for _ in self._COLUMNS)
        sets = ", ".join(f"{c} = excluded.{c}" for c in self._OVERWRITTEN)
        sql = (f"INSERT INTO {self.TABLE} ({', '.join(self._COLUMNS)}) VALUES ({marks}) "
               f"ON CONFLICT (source_key) DO UPDATE SET {sets}, tries = tries + excluded.tries")
        tries = 1 if real_run else 0
        with self.db.transaction():
            self.db.executemany(sql, [self._row(e, today, tries) for e in unique.values()])
            self.db.executemany(f"DELETE FROM {self.TABLE} WHERE source_key = ?",
                                [(k,) for k in dict.fromkeys(archived_keys)])
            self.db.execute(f"DELETE FROM {self.TABLE} WHERE sha256 <> '' "
                            "AND sha256 IN (SELECT sha256 FROM document)")

    @staticmethod
    def _row(e: NotFiledEntry, today: dt.date, tries: int) -> tuple:
        return (e.source_key, e.sha256, e.name, e.size_bytes, e.file_type, e.kind, e.reason.code, e.reason_text,
                *e.provenance.columns(), today.isoformat(), today.isoformat(), tries)
