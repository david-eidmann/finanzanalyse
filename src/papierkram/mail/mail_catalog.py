"""The whole mail index as a list of MailCatalogEntry (public read access for other modules, e.g. the
selection of 'dokumente mailtexte'): one query over all messages, fast enough for the full index."""
from __future__ import annotations

from .mail_catalog_entry import MailCatalogEntry
from .mail_error import MailError
from .mail_index import MailIndex
from .repository import MailRepository


class MailCatalog:
    def __init__(self, index: MailIndex):
        self.repo = MailRepository(index)

    def entries(self) -> list[MailCatalogEntry]:
        """every message of the index, by id"""
        return [self._entry(row) for row in self.repo.catalog_rows()]

    def entry(self, message_id: int) -> MailCatalogEntry:
        rows = self.repo.catalog_rows(message_id)
        if not rows:
            raise MailError(f"Mail {message_id} gibt es im Index nicht")
        return self._entry(rows[0])

    @classmethod
    def _entry(cls, row) -> MailCatalogEntry:
        places = tuple(sorted({tuple(p.split(MailRepository.PLACE_SEP, 1))
                               for p in (row["places"] or "").split(MailRepository.PLACES_SEP) if p}))
        return MailCatalogEntry(
            id=row["id"], message_key=row["message_key"], date=row["date"], from_name=row["from_name"],
            from_addr=row["from_addr"], from_domain=row["from_domain"], to_addrs=row["to_addrs"],
            subject=row["subject"], attachment_count=row["attachment_count"], finance_class=row["finance_class"],
            places=places, deleted=not places, parse_error=row["parse_error"])
