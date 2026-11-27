"""Turns the raw bytes of one message into a ParsedMessage, tolerant of broken MIME.

identity() reads only the header block (cheap) so a copy of an already indexed message (same
Message-ID in another folder) is not parsed in full. parse() does the full parse; a message the
email package cannot handle at all raises - the indexer records it as unparsable."""
from __future__ import annotations

import email
import email.message
import email.parser
import email.policy
import email.utils
import hashlib
import re
import time
from datetime import datetime

from .attachment_info import AttachmentInfo
from .header_decoder import HeaderDecoder
from .html_text import HtmlText
from .parsed_message import ParsedMessage
from .raw_header_policy import RawHeaderPolicy
from .raw_message import RawMessage


class MessageParser:
    BODY_MAX_CHARS = 50_000
    MESSAGE_ID = re.compile(r"<([^<>\s]+)>")
    SEPARATOR_DATE = "%a %b %d %H:%M:%S %Y"

    def __init__(self):
        self._headers = email.parser.BytesHeaderParser(policy=RawHeaderPolicy())
        self._parser = email.parser.BytesParser(policy=RawHeaderPolicy())

    # --- cheap: identity from the header block -------------------------------------------
    def identity(self, raw: RawMessage) -> str:
        return self.message_key(self._headers.parsebytes(raw.header_bytes))

    def message_key(self, msg: email.message.Message) -> str:
        value = HeaderDecoder.decode(msg.get("Message-ID", ""))
        m = self.MESSAGE_ID.search(value)
        if m:
            return m.group(1)
        if value.strip() and " " not in value.strip():
            return value.strip()
        basis = "\x1f".join(HeaderDecoder.decode(msg.get(h, "")) for h in ("Date", "From", "To", "Subject"))
        return "sha1:" + hashlib.sha1(basis.encode("utf-8", "replace")).hexdigest()

    # --- full parse ------------------------------------------------------------------------
    def parse(self, raw: RawMessage, body_max_chars: int | None = BODY_MAX_CHARS) -> ParsedMessage:
        msg = self._parser.parsebytes(raw.message_bytes)
        senders = HeaderDecoder.addresses(msg.get("From"))
        from_name, from_addr = senders[0] if senders else ("", "")
        recipients = HeaderDecoder.addresses(msg.get("To")) + HeaderDecoder.addresses(msg.get("Cc"))
        parsed = ParsedMessage(
            message_key=self.message_key(msg),
            date=self._date(msg.get("Date"), raw.separator),
            from_name=from_name, from_addr=from_addr,
            to=", ".join(addr or name for name, addr in recipients),
            subject=HeaderDecoder.decode(msg.get("Subject")),
            size=raw.length,
        )
        plain, html = [], []
        for part in msg.walk():
            if part.is_multipart():
                continue
            ctype = part.get_content_type()
            filename = self._attachment_name(part)
            if filename is not None:
                size = len(self._payload(part))
                parsed.attachments.append(AttachmentInfo(len(parsed.attachments), filename, ctype, size))
            elif ctype == "text/plain":
                plain.append(self.part_text(part))
            elif ctype == "text/html":
                html.append(HtmlText.convert(self.part_text(part)))
        body = "\n\n".join(t for t in plain if t.strip()) or "\n\n".join(t for t in html if t.strip())
        parsed.body_text = body if body_max_chars is None else body[:body_max_chars]
        return parsed

    def parse_message(self, raw: RawMessage) -> email.message.Message:
        """the email.message object (for show and extract)"""
        return self._parser.parsebytes(raw.message_bytes)

    # --- helpers -------------------------------------------------------------------------
    @staticmethod
    def _payload(part: email.message.Message) -> bytes:
        try:
            data = part.get_payload(decode=True)
        except (ValueError, TypeError, AssertionError):
            data = None
        if data is None:
            raw = part.get_payload()
            data = raw.encode("utf-8", "surrogateescape") if isinstance(raw, str) else b""
        return data

    @classmethod
    def part_text(cls, part: email.message.Message) -> str:
        return HeaderDecoder.bytes_to_text(cls._payload(part), part.get_content_charset())

    @staticmethod
    def _attachment_name(part: email.message.Message) -> str | None:
        """the decoded file name if the part is an attachment ('' if it has none), else None"""
        try:
            name = part.get_filename()
        except (ValueError, TypeError, LookupError, AssertionError):
            name = None
        if name:
            return HeaderDecoder.decode(name)
        disposition = (part.get("Content-Disposition") or "").split(";")[0].strip().lower()
        return "" if disposition == "attachment" else None

    @classmethod
    def attachment_parts(cls, msg: email.message.Message) -> list[tuple[AttachmentInfo, bytes]]:
        """(info, decoded bytes) for every attachment, numbered exactly as in parse()"""
        result = []
        for part in msg.walk():
            if part.is_multipart():
                continue
            filename = cls._attachment_name(part)
            if filename is not None:
                data = cls._payload(part)
                result.append((AttachmentInfo(len(result), filename, part.get_content_type(), len(data)), data))
        return result

    @classmethod
    def _date(cls, header, separator: bytes) -> str | None:
        value = HeaderDecoder.decode(header)
        if value:
            try:
                dt = email.utils.parsedate_to_datetime(value)
                if dt is not None:
                    if dt.tzinfo is not None:
                        dt = dt.astimezone().replace(tzinfo=None)
                    if 1980 <= dt.year <= 2100:
                        return dt.isoformat(timespec="seconds")
            except (TypeError, ValueError, IndexError, OverflowError):
                pass
        text = separator[5:].decode("ascii", "replace").strip()
        if text.startswith("- "):
            text = text[2:]
        else:
            text = text.partition(" ")[2]
        try:
            return datetime(*time.strptime(" ".join(text.split()[:5]), cls.SEPARATOR_DATE)[:6]).isoformat()
        except ValueError:
            return None
