"""Fingerprint of the start of one message in an mbox file, used to tell 'messages were
appended' from 'the file was compacted or rewritten'. The fingerprint covers at most the
message itself (never bytes appended after it) and leaves out X-Mozilla-Status lines, because
Thunderbird rewrites them in place whenever a flag changes. Format: '<length>:<sha1>'."""
from __future__ import annotations

import hashlib
import re
from pathlib import Path


class MboxProbe:
    LENGTH = 1024
    STATUS_LINES = re.compile(rb"^X-Mozilla-Status2?:[^\n]*\n", re.MULTILINE)

    def __init__(self, path: Path | str):
        self.path = Path(path)

    def take(self, offset: int, message_length: int) -> str:
        length = min(self.LENGTH, message_length)
        return f"{length}:{self._hash(self._read(offset, length))}"

    def matches(self, offset: int, probe: str) -> bool:
        length_text, _, digest = probe.partition(":")
        if not length_text.isdigit():
            return False
        data = self._read(offset, int(length_text))
        return len(data) == int(length_text) and self._hash(data) == digest

    def _read(self, offset: int, length: int) -> bytes:
        with open(self.path, "rb") as f:
            f.seek(offset)
            return f.read(length)

    def _hash(self, data: bytes) -> str:
        return hashlib.sha1(self.STATUS_LINES.sub(b"", data)).hexdigest()
