"""One attachment of a message as recorded in the index."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AttachmentInfo:
    position: int        # index among the message's attachments (0, 1, ...), used by extract
    filename: str        # decoded original name ('' if the part has none)
    content_type: str    # e.g. 'application/pdf'
    size: int            # decoded bytes

    def matches_type(self, wanted: str) -> bool:
        """'pdf' matches content type application/pdf or a name ending in .pdf
        (MailSearch applies the same rule in SQL)"""
        wanted = wanted.lower().lstrip(".")
        return wanted in self.content_type.lower() or self.filename.lower().endswith("." + wanted)
