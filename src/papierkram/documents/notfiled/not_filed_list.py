"""Writes the list 'nicht aufgenommen' (document_not_filed) at the end of a run, in ONE transaction:

- every entry of the run is upserted by its source key: first_seen kept, last_seen today, reason,
  sha256, size, name and place overwritten; tries + 1 only for a real run (a preview does not count);
- the sources the run saw archived (stored, already known, stored as a version: archived_keys) are
  removed;
- every row whose sha256 is in the archive index (document) is removed - it got in by another way.

Never by a place of discovery alone (a mail place can name two attachments of the same name): a row
without sha256 whose place got in is only hidden by NotFiledListing, under its stricter rule.

The entries of one call are unique by key (the last one wins). Called at the end of an intake or mail
run; the caller holds the archive run lock.

relabel(): sets the reason of existing rows by key (kind from the reason; seen, tries and place kept) -
'dokumente ausschliessen' marks an excluded row at once and puts its old reason back on the way back."""
from __future__ import annotations

import datetime as dt
from typing import Iterable

from ..archive.provenance import Provenance
from .not_filed_entry import NotFiledEntry
from .not_filed_reason import NotFiledReason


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

    def relabel(self, changes: Iterable[tuple[str, NotFiledReason, str]], only: NotFiledReason | None = None) -> int:
        """changes: (source_key, reason, reason_text); a key without a row is skipped; only: change a row
        only while it has this reason; returns the rows changed"""
        changed = 0
        extra, params = ("AND reason = ?", (only.code,)) if only is not None else ("", ())
        with self.db.transaction():
            for key, reason, text in changes:
                cursor = self.db.execute(f"UPDATE {self.TABLE} SET kind = ?, reason = ?, reason_text = ? "
                                         f"WHERE source_key = ? {extra}", (reason.kind, reason.code, text, key, *params))
                changed += cursor.rowcount
        return changed

    @staticmethod
    def _row(e: NotFiledEntry, today: dt.date, tries: int) -> tuple:
        return (e.source_key, e.sha256, e.name, e.size_bytes, e.file_type, e.kind, e.reason.code, e.reason_text,
                *e.provenance.columns(), today.isoformat(), today.isoformat(), tries)
