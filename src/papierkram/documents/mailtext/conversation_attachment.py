"""One attachment of a mail in a conversation file - only its name, type and size (the attachment itself
is a document of its own, or not archived at all; the conversation's text only names it).

Canonical on construction, so that ConversationFile.parse(render(x)) == x: name = HeaderValue.clean;
content_type = the media type only ('application/pdf; name=x' -> 'application/pdf'), lower case, '' when
it is not of the form type/subtype; size = bytes, an int >= 0 (ValueError otherwise)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .header_value import HeaderValue


@dataclass(frozen=True)
class ConversationAttachment:
    MEDIA_TYPE = re.compile(r"[a-z0-9!#$&^_.+-]+/[a-z0-9!#$&^_.+-]+")

    name: str
    content_type: str = ""
    size: int = 0

    def __post_init__(self):
        object.__setattr__(self, "name", HeaderValue.clean(self.name))
        media = "".join(str(self.content_type or "").split(";", 1)[0].split()).lower()
        object.__setattr__(self, "content_type", media if self.MEDIA_TYPE.fullmatch(media) else "")
        if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 0:
            raise ValueError(f"attachment {self.name!r}: size must be an int >= 0, not {self.size!r}")
