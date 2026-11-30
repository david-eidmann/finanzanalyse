"""The paid failures (document_paid_failure, migration 0202): a file whose API call(s) were billed and
whose content did not get into the archive - refused, cut off, an unreadable or incomplete answer, a
budget stop between calls, a store failure after a good answer. Remembered per sha256 right after the
failure (IntakeStep, main thread), so the next run does not send - and pay for - the same content again
(check: PaidFailureError, nothing sent) unless Gunnar asks for it ('--nochmal'); a cut-off answer is
tried again by itself once [dokumente] max_output_tokens is above the limit that cut it off. Rows are
money already spent: never deleted (ArchiveCost adds total_usd()), not cleared by 'reindex'.

Reading works on any connection with query/query_one (also a read-only one); a database without the
table (not migrated to 0202) raises NotFiledTableError."""
from __future__ import annotations

import datetime as dt
import sqlite3
from decimal import Decimal

from ..intake.paid_failure_error import PaidFailureError
from ..transcription.transcription_usage import TranscriptionUsage
from .not_filed_table_error import NotFiledTableError
from .paid_failure import PaidFailure


class PaidFailures:
    TABLE = "document_paid_failure"

    def __init__(self, database):
        self.db = database

    # --- write ---------------------------------------------------------------------------------------
    def record(self, sha256: str, reason: str, reason_text: str, max_tokens: int,
               usage: TranscriptionUsage | None, today: dt.date, calls: int = 1) -> PaidFailure:
        """one more failure of this content after `calls` paid call(s): calls and cost summed, reason,
        text and output limit of this failure; first_failed kept"""
        if reason not in PaidFailure.LABELS:
            raise ValueError(f"paid failure reason {reason!r}")
        cost = usage.cost() if usage is not None else None
        with self.db.transaction():
            old = self.find(sha256)
            total = old.cost_usd if old is not None else None
            if cost is not None:
                total = cost if total is None else total + cost
            row = PaidFailure(sha256, reason, reason_text, max_tokens, (old.calls if old else 0) + calls, total,
                              old.first_failed if old else today, today)
            self.db.execute(
                f"INSERT INTO {self.TABLE} (sha256, reason, reason_text, max_tokens, calls, cost_usd, first_failed, "
                "last_failed) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (sha256) DO UPDATE SET "
                "reason = excluded.reason, reason_text = excluded.reason_text, max_tokens = excluded.max_tokens, "
                "calls = excluded.calls, cost_usd = excluded.cost_usd, last_failed = excluded.last_failed",
                (row.sha256, row.reason, row.reason_text, row.max_tokens, row.calls,
                 str(row.cost_usd) if row.cost_usd is not None else None, row.first_failed.isoformat(),
                 row.last_failed.isoformat()))
        return row

    # --- read ----------------------------------------------------------------------------------------
    def find(self, sha256: str) -> PaidFailure | None:
        row = self._query_one(f"SELECT * FROM {self.TABLE} WHERE sha256 = ?", (sha256,))
        return self.of_row(row) if row is not None else None

    def check(self, sha256: str, name: str, max_tokens: int, retry: bool) -> None:
        """PaidFailureError when this content failed after a paid call before - unless retry ('--nochmal')
        or the failure was a cut-off answer and max_tokens is now above the limit that cut it off"""
        failure = self.find(sha256)
        if failure is None or retry:
            return
        if failure.retryable_by_limit and max_tokens > failure.max_tokens:
            return
        if failure.retryable_by_limit:
            hint = (f"an der Grenze von {failure.max_tokens} Ausgabe-Tokens abgebrochen; PDF teilen, mit --lokal "
                    "ablegen, [dokumente] max_output_tokens erhöhen oder mit --nochmal erneut senden")
        else:
            hint = f"{failure.label}: {failure.reason_text}; mit --nochmal erneut senden"
        raise PaidFailureError(
            f"{name}: am {failure.last_failed:%d.%m.%Y} schon einmal an die API geschickt und bezahlt "
            f"({failure.cost_text()}), aber nicht abgelegt - nichts gesendet ({hint})", failure)

    def total_usd(self) -> Decimal:
        """what all paid failures cost (the priced ones)"""
        rows = self._query(f"SELECT cost_usd FROM {self.TABLE} WHERE cost_usd IS NOT NULL")
        return sum((Decimal(r["cost_usd"]) for r in rows), Decimal(0))

    @staticmethod
    def of_row(row) -> PaidFailure:
        return PaidFailure(row["sha256"], row["reason"], row["reason_text"], row["max_tokens"], row["calls"],
                           Decimal(row["cost_usd"]) if row["cost_usd"] is not None else None,
                           dt.date.fromisoformat(row["first_failed"]), dt.date.fromisoformat(row["last_failed"]))

    def _query(self, sql: str, params=()) -> list:
        try:
            return self.db.query(sql, params)
        except sqlite3.OperationalError as e:
            NotFiledTableError.raise_if_missing(e)
            raise

    def _query_one(self, sql: str, params=()):
        try:
            return self.db.query_one(sql, params)
        except sqlite3.OperationalError as e:
            NotFiledTableError.raise_if_missing(e)
            raise
