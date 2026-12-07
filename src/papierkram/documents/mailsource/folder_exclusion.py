"""Mail folders that hold no post: [mail] ohne_ordner of regeln/archivquellen.toml (drafts, templates, the
outbox - a draft the web mailer saved while Gunnar wrote is not a mail he sent or received). A mail whose
EVERY live copy lies in such a folder is taken by no mail command of the archive - not its attachments
('dokumente mails', also with --ids), not its text ('dokumente mailtexte'), and it is no companion of a
conversation either. One live copy anywhere else (the sent copy in 'Sent', the received one in 'INBOX', an
archive or the trash) keeps it a mail like any other: the rule can never drop sent or received post.

A pattern is a folder NAME (fnmatch * ?, NFC + casefold - SourceRules.matches, the same matching as
[ordner]) and is checked against every folder of the path: 'drafts' matches 'DRAFTS' and 'INBOX/Drafts',
never 'Drafts-Archiv' or 'INBOX/Steuer'. The places of a mail are those of the mail index (account,
folder of each live copy - MailCatalogEntry.places, MailRepository.places_by_key)."""
from __future__ import annotations

from typing import Iterable

from ..intake.source_rules import SourceRules


class FolderExclusion:
    SEPARATOR = "/"                        # between the folders of a path in the mail index ('INBOX/Drafts')

    def __init__(self, patterns: Iterable[str]):
        self.patterns: tuple[str, ...] = tuple(dict.fromkeys(p.strip() for p in patterns if p and p.strip()))

    def folder_hit(self, folder: str) -> str | None:
        """the first pattern one folder of this path matches, else None"""
        for part in (folder or "").split(self.SEPARATOR):
            hit = SourceRules.matches(part.strip(), self.patterns)
            if hit is not None:
                return hit
        return None

    def match(self, places: Iterable[tuple[str, str]]) -> str | None:
        """the pattern of the first place when EVERY live place (account, folder) of one mail lies in a
        folder without post; None when one place lies elsewhere, without patterns or without any live place"""
        if not self.patterns:
            return None
        hits = [self.folder_hit(folder) for _, folder in places]
        if not hits or any(hit is None for hit in hits):
            return None
        return hits[0]
