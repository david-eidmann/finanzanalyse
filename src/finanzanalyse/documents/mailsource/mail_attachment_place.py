"""Where a mail attachment lies, from the mail index alone (SearchHit + its attachment list) - for the
list 'nicht aufgenommen' when the attachment is never extracted (left out, or its mail unreadable).
The Provenance carries the same values an extracted attachment gets through its JSON
(MailInboxItem.provenance: date, 'Name <adresse>', subject, the attachment's name, Message-ID, index
id), so both build the same NotFiledKey. Two attachments of the same name in one mail are counted in
the index's attachment order (same_name_index)."""
from __future__ import annotations

import datetime as dt

from ...mail.mail_extractor import MailExtractor
from ...mail.search_hit import SearchHit
from ..archive.provenance import Provenance
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason


class MailAttachmentPlace:
    def __init__(self, hit: SearchHit):
        self.hit = hit

    def provenance(self, name: str) -> Provenance:
        hit = self.hit
        try:
            day = dt.date.fromisoformat(hit.date[:10]) if hit.date else None
        except ValueError:
            day = None
        # the sender as the mail module writes it into the JSON of an extract ('from')
        sender = f"{hit.from_name} <{hit.from_addr}>".strip() if hit.from_name else hit.from_addr
        return Provenance.mail(datum=day, absender=sender, betreff=hit.subject or "", anhang=name,
                               message_id=hit.message_id, mail_id=hit.id)

    def entries(self, reasons: list[tuple[NotFiledReason, str] | None]) -> list[NotFiledEntry]:
        """per attachment of the hit (same order as hit.attachments): None (no entry) or (reason, text)"""
        seen: dict[str, int] = {}
        entries = []
        for attachment, item in zip(self.hit.attachments, reasons):
            # a nameless attachment: the file name the extractor would give it (as an extract's anhang)
            name = attachment["filename"] or MailExtractor.safe_name("", attachment.get("content_type") or "",
                                                                      attachment.get("position") or 0)
            seen[name] = seen.get(name, 0) + 1
            if item is None:
                continue
            reason, text = item
            entries.append(NotFiledEntry.of(self.provenance(name), reason, text, name=name,
                                            size_bytes=attachment.get("size"), same_name_index=seen[name]))
        return entries
