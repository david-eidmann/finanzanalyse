"""Paid answers that hit the output limit (review M2): an API call whose transcript stopped at max_tokens
is billed and thrown away. It is remembered per sha256 (table document_truncated_call, migration 0201;
not derived from the sidecars, so 'reindex' keeps it), and the next run refuses the same content
locally - unless [dokumente] max_output_tokens is now higher than the limit that failed: raising it
is the way to ask for another try. Written on the main thread only (IntakeStep)."""
from __future__ import annotations

import datetime as dt

from ...db.database import Database
from ..transcription.errors import DocumentTooLongError
from ..transcription.output_limit import OutputLimit
from ..transcription.transcription_usage import TranscriptionUsage


class TruncatedCalls:
    TABLE = "document_truncated_call"

    def __init__(self, db: Database):
        self.db = db

    def record(self, sha256: str, max_tokens: int, usage: TranscriptionUsage | None, today: dt.date) -> None:
        cost = usage.cost() if usage is not None else None
        self.db.execute(
            f"INSERT INTO {self.TABLE} (sha256, max_tokens, output_tokens, cost_usd, failed_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (sha256) DO UPDATE SET max_tokens = excluded.max_tokens, output_tokens = "
            "excluded.output_tokens, cost_usd = excluded.cost_usd, failed_at = excluded.failed_at",
            (sha256, max_tokens, usage.output_tokens if usage is not None else 0,
             str(cost) if cost is not None else None, today.isoformat()))

    def check(self, sha256: str, name: str, max_tokens: int) -> None:
        """DocumentTooLongError when this content already failed at a limit not lower than max_tokens"""
        row = self.db.query_one(f"SELECT max_tokens, failed_at FROM {self.TABLE} WHERE sha256 = ?", (sha256,))
        if row is not None and max_tokens <= row["max_tokens"]:
            raise DocumentTooLongError(
                f"{name}: {OutputLimit.LABEL} - am {dt.date.fromisoformat(row['failed_at']):%d.%m.%Y} schon einmal "
                f"bezahlt und an der Grenze von {row['max_tokens']} Ausgabe-Tokens abgebrochen; nichts gesendet "
                "(PDF teilen, mit --lokal ablegen oder [dokumente] max_output_tokens erhöhen - dann wird es erneut "
                "versucht)")
