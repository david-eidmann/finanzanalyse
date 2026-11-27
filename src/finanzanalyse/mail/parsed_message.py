"""What the index stores about one message (decoded headers, text, attachments)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .attachment_info import AttachmentInfo


@dataclass
class ParsedMessage:
    message_key: str            # Message-ID without <>, or 'sha1:...' when it has none
    date: str | None            # local time 'YYYY-MM-DDTHH:MM:SS'
    from_name: str = ""
    from_addr: str = ""
    to: str = ""                # decoded addresses, comma separated
    subject: str = ""
    size: int = 0               # bytes in the mbox
    body_text: str = ""         # decoded text (plain, else from HTML), capped
    attachments: list[AttachmentInfo] = field(default_factory=list)
    parse_error: str | None = None

    @property
    def from_domain(self) -> str:
        return self.from_addr.rpartition("@")[2] if "@" in self.from_addr else ""

    @property
    def attachment_names(self) -> str:
        return " ".join(a.filename for a in self.attachments if a.filename)
