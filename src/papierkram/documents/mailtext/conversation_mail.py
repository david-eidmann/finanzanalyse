"""One mail of a conversation file: what ConversationFile stores and ConversationText shows.

message_id: the Message-ID as the mail module keys it (without <>); date: as the mail says (naive local
time from the index, or aware), None when unknown; sender: 'Name <address>' or the address; recipients:
one entry per recipient; own: Gunnar wrote it (a copy lies in a sent folder); body: the complete,
uncapped text of the mail.

Canonical on construction, so that ConversationFile.parse(render(x)) == x for every mail: header values
(message_id, sender, each recipient, subject) by HeaderValue.clean (one line; empty recipients dropped);
the body keeps every character, only its line ends CRLF and CR become LF and a lone surrogate becomes
U+FFFD (HeaderValue.encodable - UTF-8 cannot store it)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .conversation_attachment import ConversationAttachment
from .header_value import HeaderValue


@dataclass(frozen=True)
class ConversationMail:
    message_id: str
    date: datetime | None
    sender: str
    recipients: tuple[str, ...]
    subject: str
    own: bool
    attachments: tuple[ConversationAttachment, ...]
    body: str

    def __post_init__(self):
        for name in ("message_id", "sender", "subject"):
            object.__setattr__(self, name, HeaderValue.clean(getattr(self, name)))
        recipients = (self.recipients,) if isinstance(self.recipients, str) else (self.recipients or ())
        cleaned = (HeaderValue.clean(r) for r in recipients)
        object.__setattr__(self, "recipients", tuple(r for r in cleaned if r))
        object.__setattr__(self, "attachments", tuple(self.attachments or ()))
        object.__setattr__(self, "own", bool(self.own))
        body = HeaderValue.encodable(str(self.body or ""))
        object.__setattr__(self, "body", body.replace("\r\n", "\n").replace("\r", "\n"))
        if self.date is not None and not isinstance(self.date, datetime):
            raise ValueError(f"mail {self.message_id!r}: date must be a datetime or None, not {self.date!r}")
        if any(not isinstance(a, ConversationAttachment) for a in self.attachments):
            raise ValueError(f"mail {self.message_id!r}: attachments must be ConversationAttachment")

    @property
    def body_lines(self) -> list[str]:
        """the body as lines (an empty body has none; a final line end gives a last empty line)"""
        return self.body.split("\n") if self.body else []
