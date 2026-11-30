"""Reads the list 'nicht aufgenommen' (document_not_filed) - on any connection with query/query_one, so
also on the UI's read-only one. The list is always true against the archive index, whatever way a
file got in since:

- a row whose sha256 is in the archive (document) is hidden;
- a row without sha256 whose place is a place of discovery of an archived document (document_origin:
  a mail attachment by Message-ID - without one by mail number - and attachment name, a file by its
  path) is hidden. A place is ambiguous - a mail with several attachments of that name, a ZIP member
  path that two members share, a file path where another content lay earlier (the origin does not say
  which content got in) - so a row is hidden only when it is surely that one: its key is the plain
  one (not marked '#<n>' as a further source of the place, NotFiledKey; for 'datei' the key is
  'datei:' plus the path, no longer) AND its size is known and equals the archived document's. Rather
  one entry too many than one too few: the first of two same-named attachments left out while the
  second got in stays visible (other size), and so does the second while the first got in; a row
  without a size is never hidden by its place.

NotFiledList.record deletes only by exact key or by sha256, never by an origin, so it never removes a
row this listing would show. The paid data of a row's content (document_paid_failure, by sha256) is joined in. A database not
migrated to 0202 raises NotFiledTableError."""
from __future__ import annotations

import datetime as dt
import sqlite3
from decimal import Decimal

from ..archive.provenance import Provenance
from .not_filed_entry import NotFiledEntry
from .not_filed_reason import NotFiledReason
from .not_filed_table_error import NotFiledTableError


class NotFiledListing:
    _VISIBLE = """
        NOT (n.sha256 <> '' AND EXISTS (SELECT 1 FROM document d WHERE d.sha256 = n.sha256))
        AND NOT (n.sha256 = '' AND EXISTS (
            SELECT 1 FROM document_origin o JOIN document d ON d.sha256 = o.sha256
            WHERE o.kind = n.origin_kind AND (
                (n.origin_kind = 'mail' AND o.attachment = n.attachment
                 AND substr(n.source_key, -length(n.attachment) - 1) = ':' || n.attachment
                 AND n.size_bytes = d.size_bytes
                 AND ((n.message_key <> '' AND o.message_key = n.message_key)
                      OR (n.message_key = '' AND n.mail_id IS NOT NULL AND o.mail_id = n.mail_id)))
                OR (n.origin_kind = 'datei' AND o.path = n.path COLLATE NOCASE
                    AND length(n.source_key) = length('datei:') + length(n.path)
                    AND n.size_bytes = d.size_bytes))))"""

    def __init__(self, connection):
        self.db = connection

    def entries(self, kind: str | None = None, reason: NotFiledReason | str | None = None,
                origin: str | None = None) -> list[NotFiledEntry]:
        """the visible rows, failed first, then by reason code, newest first; filters: kind
        ('gescheitert' | 'ausgelassen'), reason (code), origin ('mail' | 'datei' | 'eingang')"""
        where, params = self._where(kind, reason, origin)
        rows = self._query(
            "SELECT n.source_key, n.sha256, n.name, n.size_bytes, n.file_type, n.reason, n.reason_text, "
            "n.origin_kind, n.mail_date,n.sender, n.subject, n.attachment, n.message_key, n.mail_id, "
            "n.path, n.modified_at, n.first_seen, n.last_seen, n.tries, f.calls AS paid_calls, "
            "f.cost_usd AS paid_usd FROM document_not_filed n "
            "LEFT JOIN document_paid_failure f ON n.sha256 <> '' AND f.sha256 = n.sha256 "
            f"WHERE {where} ORDER BY n.kind DESC, n.reason, n.last_seen DESC, n.name, n.source_key", params)
        return [self._entry(r) for r in rows]

    def counts(self, kind: str | None = None, reason: NotFiledReason | str | None = None,
               origin: str | None = None) -> dict[str, dict[str, int]]:
        """visible rows per kind and reason code: {'gescheitert': {'dateityp': 3, ...}, 'ausgelassen': {...}}"""
        where, params = self._where(kind, reason, origin)
        counts: dict[str, dict[str, int]] = {k: {} for k in NotFiledReason.KINDS}
        for r in self._query(f"SELECT n.kind, n.reason, count(*) AS n FROM document_not_filed n WHERE {where} "
                             "GROUP BY n.kind, n.reason ORDER BY n.kind DESC, n.reason", params):
            counts.setdefault(r["kind"], {})[r["reason"]] = r["n"]
        return counts

    def _where(self, kind, reason, origin) -> tuple[str, list]:
        clauses, params = [self._VISIBLE], []
        if kind is not None:
            clauses.append("n.kind = ?")
            params.append(kind)
        if reason is not None:
            clauses.append("n.reason = ?")
            params.append(reason.code if isinstance(reason, NotFiledReason) else reason)
        if origin is not None:
            clauses.append("n.origin_kind = ?")
            params.append(origin)
        return " AND ".join(clauses), params

    @staticmethod
    def _entry(r) -> NotFiledEntry:
        day = lambda v: dt.date.fromisoformat(v) if v else None
        return NotFiledEntry(r["source_key"], r["sha256"], r["name"], r["size_bytes"], r["file_type"],
                             NotFiledReason.of_code(r["reason"]), r["reason_text"],
                             Provenance.of_columns(r, kind_column="origin_kind"),
                             first_seen=day(r["first_seen"]), last_seen=day(r["last_seen"]), tries=r["tries"],
                             paid_calls=r["paid_calls"] or 0,
                             paid_usd=Decimal(r["paid_usd"]) if r["paid_usd"] is not None else None)

    def _query(self, sql: str, params) -> list:
        try:
            return self.db.query(sql, params)
        except sqlite3.OperationalError as e:
            NotFiledTableError.raise_if_missing(e)
            raise
