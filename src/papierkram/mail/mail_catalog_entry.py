"""One message of the mail index as the catalog lists it (MailCatalog): the header fields, the finance
class and where its live copies lie. No body - that is read through MessageReader when needed."""
from __future__ import annotations

from dataclasses import dataclass

from .repository import MailRepository


@dataclass(frozen=True)
class MailCatalogEntry:
    id: int
    message_key: str                         # Message-ID without <> (or the index's sha1: substitute)
    date: str | None                         # local time ISO, as the index stores it
    from_name: str
    from_addr: str
    from_domain: str
    to_addrs: str                            # recipients (To and Cc), 'a@b, c@d'
    subject: str
    attachment_count: int
    finance_class: str | None                # None = not finance relevant
    places: tuple[tuple[str, str], ...]      # (account, folder) of the live copies, sorted
    deleted: bool                            # every copy deleted (no live place)
    parse_error: str | None

    @property
    def addresses(self) -> set[str]:
        """sender, To and Cc, lower case - as MailRepository.addresses_by_key gives them"""
        return MailRepository.addresses_of(self.from_addr, self.to_addrs)

    @property
    def recipients(self) -> set[str]:
        """To and Cc alone, lower case (same definition as addresses, without the sender)"""
        return MailRepository.addresses_of(None, self.to_addrs)

    @property
    def account(self) -> str:
        """the account of the first live place ('' without one)"""
        return self.places[0][0] if self.places else ""
