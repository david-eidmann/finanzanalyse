"""A mail of the index that may be a book entry's draft or its sent mail: where it lies and how many live
copies it has there."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DraftCandidate:
    mail_id: int
    message_key: str
    date: str | None
    folder: str
    copies: int
    attachment_count: int
