"""Writes indexed messages as .eml and/or their attachments into <target>/<id>/, each file with a
JSON sidecar '<file>.json' (message-id, date, from, subject, original name, ...). Another module
sorts these into akten/ later; this one never touches akten/. Files are written atomically
(temp_<name>, then renamed); extracting the same message again rewrites identical files."""
from __future__ import annotations

import hashlib
import json
import logging
import mimetypes
import re
from datetime import datetime
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from .mail_search import MailSearch
from .message_parser import MessageParser
from .message_reader import MessageReader
from .search_hit import SearchHit

log = logging.getLogger("finanzanalyse.mail.extract")


class MailExtractor:
    UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
    RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}
    MAX_NAME = 120

    def __init__(self, search: MailSearch, reader: MessageReader):
        self.search = search
        self.reader = reader
        self.parser = MessageParser()

    def extract(self, message_id: int, target_root: Path, eml: bool = True, attachments: bool = True,
                attachment_type: str | None = None) -> list[Path]:
        hit = self.search.hit(message_id, with_attachments=False)
        raw = self.reader.read(message_id)
        target = Path(target_root) / str(message_id)
        written: list[Path] = []
        if eml:
            data = raw.message_bytes
            written.append(self._write(target / "message.eml", data, hit, None, "message/rfc822"))
        if attachments:
            used: set[str] = set()
            for info, data in self.parser.attachment_parts(self.parser.parse_message(raw)):
                if attachment_type and not info.matches_type(attachment_type):
                    continue
                name = self._unique(self.safe_name(info.filename, info.content_type, info.position), used)
                written.append(self._write(target / name, data, hit, info.filename, info.content_type))
        log.info("extracted message %d: %d files", message_id, len(written))
        return written

    def _write(self, path: Path, data: bytes, hit: SearchHit, original: str | None, ctype: str) -> Path:
        AtomicWriter(path).write_bytes(data)
        sidecar = {
            "index_id": hit.id, "message_id": hit.message_id, "date": hit.date,
            "from": f"{hit.from_name} <{hit.from_addr}>".strip() if hit.from_name else hit.from_addr,
            "subject": hit.subject, "account": hit.account, "folder": hit.folder,
            "original_name": original, "content_type": ctype, "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "finance_class": hit.finance_class, "extracted_at": datetime.now().isoformat(timespec="seconds"),
        }
        AtomicWriter(path.with_name(path.name + ".json")).write_text(
            json.dumps(sidecar, ensure_ascii=False, indent=1) + "\n")
        return path

    @classmethod
    def safe_name(cls, filename: str, content_type: str, position: int) -> str:
        """a Windows-safe file name; nameless parts become 'anhang_<n><ext>'"""
        name = cls.UNSAFE.sub("_", filename or "").strip(" .")
        if not name:
            ext = mimetypes.guess_extension(content_type) or ".bin"
            name = f"anhang_{position + 1}{ext}"
        stem, dot, ext = name.rpartition(".")
        if not dot:
            stem, ext = name, ""
        if stem.lower() in cls.RESERVED or name.lower() == "message.eml":
            stem = f"_{stem}"
        ext = f".{ext}" if dot else ""
        return stem[: cls.MAX_NAME - len(ext)] + ext

    @staticmethod
    def _unique(name: str, used: set[str]) -> str:
        candidate, n = name, 2
        stem, dot, ext = name.rpartition(".")
        while candidate.lower() in used:
            candidate = f"{stem}_{n}.{ext}" if dot else f"{name}_{n}"
            n += 1
        used.add(candidate.lower())
        return candidate
