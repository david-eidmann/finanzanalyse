"""Reads one indexed message back from its mbox file (read-only, by byte offset) and checks it is
still the same message (Message-ID), so a compacted file never yields the wrong mail."""
from __future__ import annotations

from .mail_error import MailError
from .mail_index import MailIndex
from .message_parser import MessageParser
from .raw_message import RawMessage
from .repository import MailRepository


class MessageReader:
    def __init__(self, index: MailIndex):
        self.repo = MailRepository(index)
        self.parser = MessageParser()

    def read(self, message_id: int) -> RawMessage:
        copies = self.repo.copies_of_message(message_id)
        row = self.repo.message(message_id)
        if not copies or row is None:
            raise MailError(f"Mail {message_id} gibt es im Index nicht")
        problems = []
        for copy in copies:   # live copies first
            try:
                with open(copy["path"], "rb") as f:
                    f.seek(copy["offset"])
                    data = f.read(copy["length"])
            except OSError as e:
                problems.append(f"{copy['account']}/{copy['folder']}: {e}")
                continue
            raw = RawMessage(copy["offset"], data)
            if data.startswith(b"From ") and len(data) == copy["length"] and self._same(raw, row["message_key"]):
                return raw
            problems.append(f"{copy['account']}/{copy['folder']} @ {copy['offset']}: Datei hat sich geändert")
        raise MailError(f"Mail {message_id} nicht lesbar ({'; '.join(problems)}) - "
                        "'papierkram mail index' ausführen und erneut versuchen")

    def _same(self, raw: RawMessage, key: str) -> bool:
        if key.startswith("broken:"):
            return True
        try:
            return self.parser.identity(raw) == key
        except Exception:  # noqa: BLE001 - unreadable headers: certainly not the indexed message
            return False
