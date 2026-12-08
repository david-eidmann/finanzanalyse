"""What the 'mail entwurf' commands build from the AppContext: book, finder, checker, saver, account lookup.
timing and sleep are class attributes so tests can make the waits instant."""
from __future__ import annotations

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
from .thunderbird_launcher import ThunderbirdLauncher

if TYPE_CHECKING:
    from ...app_context import AppContext


class DraftTools:
    timing = DraftTiming()
    sleep = staticmethod(time.sleep)

    def __init__(self, ctx: "AppContext"):
        self.mail = MailContext(ctx)
        self.paths = DraftPaths(ctx.data_dir)
        self.book = DraftBook(self.paths.book_file)
        self.finder = DraftFinder(self.mail)

    def checker(self) -> DraftChecker:
        return DraftChecker(self.finder, self.book, self.paths, self.timing)

    def account(self, name: str) -> ThunderbirdAccount:
        return ThunderbirdAccounts(self.mail.profile()).find(name)

    def saver(self) -> DraftSaver:
        executable = ThunderbirdInstall(self.mail.profile()).executable()
        return DraftSaver(self.finder, self.book, self.paths, ThunderbirdLauncher(executable), timing=self.timing,
                          sleep=self.sleep)
