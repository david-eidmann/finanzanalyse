"""Selects archived documents by mail address ('dokumente entfernen --mail-adresse'): a document is chosen
only when it has at least one provenance and EVERY provenance ('[[herkunft]]') is a mail to or from one
of the addresses. A document with another provenance as well (another mail, a file, the drop zone)
stays and is listed with the provenances that keep it.

A mail provenance matches an address when
- the mail index knows the mail (by its Message-ID, the provenance's message_id) and the address is its
  sender or one of its recipients (To, Cc) - read through the mail module's MailRepository, never by
  SQL into its tables; or
- the sender written in the provenance ('Name <adresse>') is the address (works without the index).
Addresses compare case-insensitively and in full (no part, no domain)."""
from __future__ import annotations

import email.utils
import logging

from ...mail.mail_context import MailContext
from ...mail.mail_error import MailError
from ...mail.repository import MailRepository
from ..archive.archived_document import ArchivedDocument
from ..archive.provenance import Provenance
from ..documents_error import DocumentsError
from .address_selection import AddressSelection

log = logging.getLogger("papierkram.documents.removal")


class MailAddressMatcher:
    def __init__(self, ctx, addresses: list[str]):
        self.ctx = ctx
        self.addresses = {self.normal(a) for a in addresses}
        bad = sorted(a for a in self.addresses if "@" not in a or " " in a)
        if bad:
            raise DocumentsError(f"Gunnar, {', '.join(bad)} ist keine Mail-Adresse (ganze Adresse, z. B. "
                                 "name@example.org)")

    @staticmethod
    def normal(address: str) -> str:
        return address.strip().strip("<>").strip().lower()

    def select(self, documents: list[ArchivedDocument]) -> AddressSelection:
        result = AddressSelection()
        keys = {p.message_id for d in documents for p in d.origins if p.art == Provenance.MAIL and p.message_id}
        known, result.note = self._index_addresses(keys)
        for d in documents:
            matching = [p for p in d.origins if self._matches(p, known)]
            if not matching:
                continue
            others = [p for p in d.origins if p not in matching]
            if others:
                result.kept.append((d, others))
            else:
                result.chosen.append(d)
        return result

    def _matches(self, p: Provenance, known: dict[str, set[str]]) -> bool:
        if p.art != Provenance.MAIL:
            return False
        sender = self.normal(email.utils.parseaddr(p.absender)[1] or p.absender)
        return sender in self.addresses or bool(known.get(p.message_id, set()) & self.addresses)

    def _index_addresses(self, keys: set[str]) -> tuple[dict[str, set[str]], str]:
        if not keys:
            return {}, ""
        try:
            index = MailContext(self.ctx).open_index(create=False)
        except MailError as e:
            log.info("mail index not asked: %s", e)
            return {}, ("Mail-Index fehlt - verglichen wurde nur der Absender in der Herkunft, Empfänger nicht "
                        "('papierkram mail index' baut ihn auf)")
        try:
            known = MailRepository(index).addresses_by_key(keys)
        finally:
            index.close()
        missing = len(keys - set(known))
        note = (f"{missing} Mail(s) der Herkunft fehlen im Mail-Index - bei ihnen zählt nur der Absender"
                if missing else "")
        return known, note
