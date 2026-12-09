"""Which drafts have been lying in a drafts folder for longer than [mail] old_draft_days (MailSettings, the one place
of the limit). The program cannot delete anything in Thunderbird, so drafts pile up; 'mail entwurf speichern' and
'liste' show the old ones and the agent asks Gunnar whether they can go (docs/mail.md, 'Alte Entwürfe').

Every draft in the folder counts, also those Gunnar wrote himself; one the program saved carries its book number
(matched by the Message-ID saved in the book or found by the last check). Head lines only, oldest first.
Which folders: 'speichern' the one of its account, 'liste' the drafts folder of every account in the book (the
latest entry's) - never other accounts of the profile."""
from __future__ import annotations

import datetime as dt
from typing import Callable

from .draft_book import DraftBook
from .draft_finder import DraftFinder
from .old_draft import OldDraft


class OldDraftSearch:
    def __init__(self, finder: DraftFinder, book: DraftBook, days: int,
                 now: Callable[[], dt.datetime] = dt.datetime.now):
        self.finder = finder
        self.book = book
        self.days = days
        self.now = now

    def book_folders(self) -> list[tuple[str, str]]:
        """(account, drafts folder) of every account the book has drafts in, the latest entry's folder"""
        folders: dict[str, str] = {}
        for entry in self.book.entries():
            folders[entry.account] = entry.drafts_folder
        return sorted(folders.items())

    def find(self, folders: list[tuple[str, str]]) -> list[OldDraft]:
        """the old drafts of these folders, oldest first; reads the index as it is (the caller refreshes it)"""
        if not folders:
            return []
        before = (self.now() - dt.timedelta(days=self.days)).isoformat(timespec="seconds")
        numbers = self._numbers()
        found = []
        for account, folder in folders:
            found += [d.with_nr(numbers.get(d.message_key)) for d in self.finder.dated_before(account, folder, before)]
        return sorted(found, key=lambda d: (d.date, d.account, d.subject))

    def _numbers(self) -> dict[str, int]:
        numbers = {}
        for entry in self.book.entries():
            numbers[entry.message_key] = entry.nr
            if entry.status is not None and entry.status.message_key:
                numbers[entry.status.message_key] = entry.nr
        return numbers
