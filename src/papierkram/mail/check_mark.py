"""The 'last checked' mark of the /mails skill, kept in the mail index (meta 'last_checked').

'New since the last check' means: indexed after the mark and dated at most WINDOW_DAYS before
it - so a rebuilt index (everything freshly indexed) does not report years of old mail as new."""
from __future__ import annotations

from datetime import datetime, timedelta

from .mail_error import MailError
from .mail_index import MailIndex


class CheckMark:
    KEY = "last_checked"
    WINDOW_DAYS = 60

    def __init__(self, index: MailIndex):
        self.index = index

    def get(self) -> str | None:
        return self.index.meta(self.KEY)

    def require(self) -> str:
        mark = self.get()
        if mark is None:
            raise MailError("Noch keine Prüfung vermerkt - beim ersten Mal mit --since JJJJ-MM-TT suchen, "
                            "danach 'papierkram mail checked' setzen")
        return mark

    def window_start(self, mark: str) -> str:
        return (datetime.fromisoformat(mark) - timedelta(days=self.WINDOW_DAYS)).isoformat(timespec="seconds")

    def set(self, at: datetime | None = None) -> str:
        value = (at or datetime.now()).isoformat(timespec="microseconds" if at is None else "seconds")
        self.index.set_meta(self.KEY, value)
        return value
