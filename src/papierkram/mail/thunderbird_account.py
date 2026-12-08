"""One mail account of the Thunderbird profile as prefs.js describes it: its directory (the account name the
index uses), the sender address of its first identity and the folders that identity saves drafts and sent
copies to (folder paths as the index writes them, e.g. 'DRAFTS', 'INBOX/Drafts', 'Sent Items')."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThunderbirdAccount:
    account: str          # directory name, e.g. 'imap.web.de' (MailboxFile.account)
    address: str          # useremail of the first identity
    drafts_folder: str    # mail.identity.<id>.draft_folder, else Thunderbird's default 'Drafts'
    sent_folder: str      # mail.identity.<id>.fcc_folder, else Thunderbird's default 'Sent'
