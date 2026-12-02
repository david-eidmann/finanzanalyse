"""Which mails 'dokumente mails' reads: the filters of 'papierkram mail search' (words, --fts, --from,
--subject, --since/--until, --account, --folder, --class, --level), restricted to finance-relevant
mails unless --alle-mails, deleted mails never, no limit on count or years - or exactly the mails of
--ids (for the /mails routine; no search filter beside it). Of these, only the mails the
AttachmentFilter selects (an attachment wanted, boilerplate, of a type nothing reads, held back, or an
image not asked for from the minimum size on - judged on the index's attachment list, no mail is read
for it); the others (only logos, signatures, images below the minimum size) are not looked at and
leave nothing on the list 'nicht aufgenommen' - except a mail named by --ids: Gunnar asked for it, so
every attachment of it is judged and the left-out ones are listed (nothing is read for them).

Only through the mail module's public classes: MailSearch.search(SearchQuery) and MailSearch.hit.
Cost: the query keeps mails with an attachment (index column), then two indexed lookups per such
mail (its copies and its attachment list) - the same the run needs for staging anyway."""
from __future__ import annotations

from dataclasses import dataclass

from ...mail.mail_search import MailSearch
from ...mail.search_hit import SearchHit
from ...mail.search_query import SearchQuery
from .attachment_filter import AttachmentFilter
from .mail_source_error import MailSourceError


@dataclass(frozen=True)
class MailSelection:
    ALL = 1_000_000_000            # 'no limit' for SearchQuery.limit (SQLite LIMIT)

    words: tuple[str, ...] = ()
    fts: str | None = None
    sender: str | None = None
    subject: str | None = None
    since: str | None = None
    until: str | None = None
    account: str | None = None
    folder: str | None = None
    finance_class: str | None = None
    finance_level: str | None = None
    all_mails: bool = False
    ids: tuple[int, ...] = ()

    def __post_init__(self):
        if self.ids and self.has_filter:
            raise MailSourceError("--ids nimmt genau diese Mails - Suchfilter (Wörter, --from, --since, "
                                  "--alle-mails, ...) nicht dazu angeben")
        bad = [i for i in self.ids if i <= 0]
        if bad:
            raise MailSourceError(f"--ids {bad[0]}: Mail-Nummer aus 'papierkram mail search' erwartet")

    @property
    def narrowing(self) -> bool:
        """a filter of the search itself (words, sender, dates, folder, ...)"""
        return bool(self.words or self.fts or self.sender or self.subject or self.since or self.until
                    or self.account or self.folder)

    @property
    def has_filter(self) -> bool:
        return self.narrowing or bool(self.finance_class or self.finance_level or self.all_mails)

    def query(self) -> SearchQuery:
        return SearchQuery(text=" ".join(self.words) or None, fts=self.fts, sender=self.sender,
                           subject=self.subject, since=self.since, until=self.until, account=self.account,
                           folder=self.folder, has_attachment=True,
                           finance=not self.all_mails, finance_class=self.finance_class,
                           finance_level=self.finance_level, include_deleted=False, limit=self.ALL)

    def hits(self, search: MailSearch, attachment_filter: AttachmentFilter) -> list[SearchHit]:
        """the selected mails with their attachment lists, newest first (--ids: in the order given) -
        only those with an attachment the filter wants (AttachmentFilter.selects); a mail named by --ids
        is looked at whenever it has an attachment: each one left out gets its entry with today's
        reason (an entry of an earlier rule - 'dateityp' for a signature - is refreshed that way)"""
        if self.ids:
            found = [search.hit(i, with_attachments=True) for i in dict.fromkeys(self.ids)]
            return [hit for hit in found if hit.attachments]
        found = search.search(self.query(), with_attachments=True)
        return [hit for hit in found if attachment_filter.selects(hit.attachments)]

    def describe(self) -> str:
        """one German phrase for the report"""
        if self.ids:
            return f"die Mails {', '.join(str(i) for i in self.ids)}"
        kind = "alle Mails" if self.all_mails else "finanzrelevante Mails"
        if self.finance_level:
            kind += f" (Stufe {self.finance_level})"
        if self.finance_class:
            kind += f" (Klasse {self.finance_class})"
        return kind + (" mit Suchfilter" if self.narrowing else "")
