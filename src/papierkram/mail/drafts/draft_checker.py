"""'mail entwurf stand' for one book entry: where its draft is now and whether its text still is the saved one.

Order of the answer: a matching mail in the sent folder means 'gesendet' (with whether its text differs from the
saved draft); else the drafts folder: the newest matching mail counts (Thunderbird sometimes leaves two copies when
saving again; the number of copies is reported) - same normalised text = 'unveraendert', else 'bearbeitet';
nothing anywhere = 'nicht_gefunden'. The time window starts slack seconds before the entry was saved and ends
where the next entry to the same account and subject was saved (its drafts belong to that one)."""
from __future__ import annotations

import datetime as dt
from typing import Callable

from ...core.errors import UserError
from .draft_book import DraftBook
from .draft_check import DraftCheck
from .draft_diff import DraftDiff
from .draft_entry import DraftEntry
from .draft_error import DraftError
from .draft_finder import DraftFinder
from .draft_paths import DraftPaths
from .draft_status import DraftStatus
from .draft_text import DraftText
from .draft_timing import DraftTiming


class DraftChecker:
    def __init__(self, finder: DraftFinder, book: DraftBook, paths: DraftPaths, timing: DraftTiming = DraftTiming(),
                 now: Callable[[], dt.datetime] = dt.datetime.now):
        self.finder = finder
        self.book = book
        self.paths = paths
        self.timing = timing
        self.now = now

    def check(self, entry: DraftEntry, refresh: bool = True) -> DraftCheck:
        """the current state of entry (the index refreshed first unless refresh=False); recorded in the book"""
        if refresh:
            self.finder.refresh()
        saved_text = self._saved_text(entry)
        since = (dt.datetime.fromisoformat(entry.created) - dt.timedelta(seconds=self.timing.slack_s)) \
            .isoformat(timespec="seconds")
        successor = self.book.successor(entry)
        until = successor.created if successor else None
        others = self.book.message_keys() - {entry.message_key}
        checked_at = self.now().isoformat(timespec="seconds")

        sent = self.finder.find(entry.account, entry.sent_folder, entry.subject, entry.to, since, until,
                                exclude=others)
        if sent:
            return self._record(entry, DraftStatus.SENT, sent[0], sum(c.copies for c in sent), saved_text, checked_at)
        drafts = self.finder.find(entry.account, entry.drafts_folder, entry.subject, entry.to, since, until,
                                  keys={entry.message_key}, exclude=others)
        if not drafts:
            status = DraftStatus(DraftStatus.MISSING, checked_at)
            return DraftCheck(self.book.set_status(entry.nr, status), status)
        return self._record(entry, None, drafts[0], sum(c.copies for c in drafts), saved_text, checked_at)

    def _record(self, entry: DraftEntry, state: str | None, newest, copies: int, saved_text: str,
                checked_at: str) -> DraftCheck:
        try:
            text = self.finder.message(newest.mail_id).body_text
        except UserError as e:
            raise DraftError(f"Entwurf Nr. {entry.nr}: Mail {newest.mail_id} im Ordner {newest.folder} nicht lesbar "
                             f"({e})") from None
        text_hash = DraftText.sha256(text)
        differs = text_hash != entry.text_sha256
        if state is None:
            state = DraftStatus.EDITED if differs else DraftStatus.UNCHANGED
        status = DraftStatus(state, checked_at, mail_id=newest.mail_id, message_key=newest.message_key,
                             folder=newest.folder, copies=copies, text_sha256=text_hash, text_differs=differs)
        changes = DraftDiff(saved_text, text).changes() if differs else []
        return DraftCheck(self.book.set_status(entry.nr, status), status, changes)

    def _saved_text(self, entry: DraftEntry) -> str:
        path = self.paths.draft_file(entry.nr)
        if not path.is_file():
            raise DraftError(f"Entwurf Nr. {entry.nr}: die Textkopie {path} fehlt - ohne sie kann ich nicht vergleichen")
        return path.read_text(encoding="utf-8")
