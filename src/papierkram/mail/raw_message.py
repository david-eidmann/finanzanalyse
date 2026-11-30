"""One message as stored in an mbox file: byte offset of its 'From ' line and its bytes."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RawMessage:
    offset: int   # byte offset of the 'From ' separator line in the mbox file
    data: bytes   # separator line + headers + body, as stored

    HEADER_END = re.compile(rb"\r?\n\r?\n")
    ESCAPED_FROM = re.compile(rb"^>(>*From )", re.MULTILINE)

    @property
    def length(self) -> int:
        return len(self.data)

    @property
    def separator(self) -> bytes:
        """the 'From ...' line without its line break"""
        end = self.data.find(b"\n")
        return self.data[: end if end >= 0 else len(self.data)].rstrip(b"\r")

    @property
    def message_bytes(self) -> bytes:
        """the RFC 822 message: separator line removed, mboxrd '>From ' escaping undone"""
        end = self.data.find(b"\n")
        body = self.data[end + 1:] if self.data.startswith(b"From ") and end >= 0 else self.data
        return self.ESCAPED_FROM.sub(rb"\1", body)

    @property
    def header_bytes(self) -> bytes:
        """the header block (without the separator line), cheap to read without a full parse"""
        msg = self.data
        start = msg.find(b"\n") + 1 if msg.startswith(b"From ") else 0
        m = self.HEADER_END.search(msg, start)
        return msg[start: m.start() if m else len(msg)]
