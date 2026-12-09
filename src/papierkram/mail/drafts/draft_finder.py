"""The drafts book's view of the mail index: refresh it (like 'papierkram mail index', quietly), find the mails
in a folder of an account that match a draft, list the old ones of a folder (head only), read a mail's text.

A mail matches when it lies live in exactly that folder, its subject is the draft's (DraftText.subject_key),
every recipient of the draft is among its To/Cc, and its Date lies in the window [since, until) - or when it
carries one of the given Message-IDs (the saved draft itself). Newest first: by Date, then by index id."""
from __future__ import annotations

import logging

from ..mail_context import MailContext
from ..mail_indexer import MailIndexer
from ..message_parser import MessageParser
from ..message_reader import MessageReader
from ..parsed_message import ParsedMessage
from ..repository import MailRepository
from .draft_candidate import DraftCandidate
from .draft_text import DraftText
from .old_draft import OldDraft

log = logging.getLogger("papierkram.mail.drafts")


class DraftFinder:
    def __init__(self, mail: MailContext):
        self.mail = mail

    def refresh(self) -> None:
        with self.mail.open_index(create=True) as index:
            stats = MailIndexer(index, self.mail.finance_filter()).run(self.mail.profile().mailbox_files())
        log.info("mail index refreshed for drafts: %d new mails", stats.messages_new)

    def find(self, account: str, folder: str, subject: str, to: tuple[str, ...], since: str,
             until: str | None = None, keys: set[str] | frozenset[str] = frozenset(),
             exclude: set[str] | frozenset[str] = frozenset()) -> list[DraftCandidate]:
        wanted_subject = DraftText.subject_key(subject)
        wanted_to = {a.strip().lower() for a in to}
        with self.mail.open_index() as index:
            rows = MailRepository(index).live_messages_in(account, folder)
        found = []
        for row in rows:
            if row["message_key"] in exclude:
                continue
            own = row["message_key"] in keys
            dated = row["date"] is not None and row["date"] >= since and (until is None or row["date"] < until)
            same = (DraftText.subject_key(row["subject"]) == wanted_subject
                    and wanted_to <= MailRepository.addresses_of(None, row["to_addrs"]))
            if own or (dated and same):
                found.append(DraftCandidate(mail_id=row["id"], message_key=row["message_key"], date=row["date"],
                                            folder=row["folder"], copies=row["copies"],
                                            attachment_count=row["attachment_count"]))
        return found

    def dated_before(self, account: str, folder: str, before: str) -> list[OldDraft]:
        """every live mail in exactly this folder of the account dated before the local ISO time (head only: date,
        recipients, subject - never the text); a mail without Date is left out (its age is unknown)"""
        with self.mail.open_index() as index:
            rows = MailRepository(index).live_messages_in(account, folder)
        return [OldDraft(date=row["date"], account=account, folder=row["folder"],
                         to=tuple(sorted(MailRepository.addresses_of(None, row["to_addrs"]))),
                         subject=row["subject"] or "", message_key=row["message_key"])
                for row in rows if row["date"] is not None and row["date"] < before]

    def message(self, mail_id: int) -> ParsedMessage:
        with self.mail.open_index() as index:
            raw = MessageReader(index).read(mail_id)
        return MessageParser().parse(raw, body_max_chars=None)
