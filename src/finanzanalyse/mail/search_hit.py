"""One search result with what a table row or the JSON output needs."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class SearchHit:
    id: int
    date: str | None
    account: str
    folder: str
    from_name: str
    from_addr: str
    subject: str
    size: int
    attachment_count: int
    finance_class: str | None
    finance_level: str | None
    finance_reason: str
    finance_signals: str
    message_id: str
    deleted: bool
    attachments: list[dict] = field(default_factory=list)   # filled for JSON output

    def to_dict(self) -> dict:
        return asdict(self)
