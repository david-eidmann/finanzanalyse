"""Filters of 'papierkram mail search' (all optional, combined with AND)."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SearchQuery:
    text: str | None = None            # words that must all occur (subject, sender, attachment names, text)
    fts: str | None = None             # raw SQLite FTS5 expression, e.g. '"DA-X 1818" OR generali'
    sender: str | None = None          # part of the sender address or name
    subject: str | None = None         # part of the subject
    since: str | None = None           # 'YYYY-MM-DD' (inclusive)
    until: str | None = None           # 'YYYY-MM-DD' (inclusive)
    account: str | None = None         # part of the account directory name, e.g. 'web.de'
    folder: str | None = None          # part of the folder, e.g. 'INBOX'
    has_attachment: bool = False
    attachment_type: str | None = None  # 'pdf' -> content type or file extension
    finance: bool = False
    finance_class: str | None = None
    finance_level: str | None = None   # 'hoch' | 'mittel'
    new_since: str | None = None       # indexed after this timestamp (last check)
    new_window_from: str | None = None  # ... and dated after this (keeps a rebuild from flooding)
    include_deleted: bool = False
    limit: int = 50
