"""What the 'mail entwurf' commands build from the AppContext: book, finder, checker, saver, account lookup, the
old drafts of the drafts folders.
timing, sleep and now are class attributes so tests can make the waits instant and move the clock."""
from __future__ import annotations

import datetime as dt
import time
from typing import TYPE_CHECKING

from ..mail_context import MailContext
from ..thunderbird_account import ThunderbirdAccount
from ..thunderbird_accounts import ThunderbirdAccounts
from ..thunderbird_install import ThunderbirdInstall
from .draft_book import DraftBook
from .draft_checker import DraftChecker
from .draft_finder import DraftFinder
from .draft_paths import DraftPaths
from .draft_saver import DraftSaver
from .draft_timing import DraftTiming
from .old_draft import OldDraft
from .old_draft_search import OldDraftSearch
from .thunderbird_launcher import ThunderbirdLauncher

if TYPE_CHECKING:
    from ...app_context import AppContext


class DraftTools:
    timing = DraftTiming()
    sleep = staticmethod(time.sleep)
    now = staticmethod(dt.datetime.now)      # the age of old drafts is measured from here

    def __init__(self, ctx: "AppContext"):
        self.mail = MailContext(ctx)
        self.paths = DraftPaths(ctx.data_dir)
        self.book = DraftBook(self.paths.book_file)
        self.finder = DraftFinder(self.mail)

    @property
    def old_draft_days(self) -> int:
        return self.mail.settings.old_draft_days

    def old_drafts(self, folders: list[tuple[str, str]] | None = None, refresh: bool = True) -> list[OldDraft]:
        """the old drafts of these (account, drafts folder) pairs - None: every account of the book - from the
        refreshed index (refresh=False when the caller just refreshed it)"""
        search = OldDraftSearch(self.finder, self.book, self.old_draft_days, now=self.now)
        folders = search.book_folders() if folders is None else folders
        if not folders:
            return []
        if refresh:
            self.finder.refresh()
        return search.find(folders)

    def checker(self) -> DraftChecker:
        return DraftChecker(self.finder, self.book, self.paths, self.timing)

    def account(self, name: str) -> ThunderbirdAccount:
        return ThunderbirdAccounts(self.mail.profile()).find(name)

    def saver(self) -> DraftSaver:
        executable = ThunderbirdInstall(self.mail.profile()).executable()
        return DraftSaver(self.finder, self.book, self.paths, ThunderbirdLauncher(executable), timing=self.timing,
                          sleep=self.sleep)
