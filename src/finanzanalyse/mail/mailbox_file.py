"""One mbox file of a Thunderbird profile: which account and folder it belongs to."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MailboxFile:
    account: str   # directory name of the account, e.g. 'imap.web.de' (never the mail address)
    folder: str    # folder path inside the account, e.g. 'INBOX/Sent' ('.sbd' removed)
    path: Path     # absolute path of the mbox file

    @property
    def key(self) -> str:
        """stable identity in the index"""
        return f"{self.account}/{self.folder}"
