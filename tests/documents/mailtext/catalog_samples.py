"""Invented mail catalog entries and the shipped rules for the selection tests of 'dokumente mailtexte'."""
import itertools

from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.documents.mailsource.address_exclusion import AddressExclusion
from finanzanalyse.documents.mailtext.hold_back import HoldBack
from finanzanalyse.documents.mailtext.mail_text_planner import MailTextPlanner
from finanzanalyse.documents.mailtext.mail_text_rules import MailTextRules
from finanzanalyse.mail.mail_catalog_entry import MailCatalogEntry

GUNNAR = "gunnar@example.de"
RULES_FILE = DataDir.repo_root() / "regeln" / MailTextRules.FILE_NAME


class CatalogSamples:
    _ids = itertools.count(1)

    @classmethod
    def rules(cls) -> MailTextRules:
        return MailTextRules.from_file(RULES_FILE)

    @classmethod
    def mail(cls, subject: str, sender: str = "service@laden.example", date: str = "2026-01-10T10:00:00",
             to: str = GUNNAR, folder: str = "INBOX", account: str = "imap.example.de", finance: str | None = None,
             deleted: bool = False) -> MailCatalogEntry:
        mail_id = next(cls._ids)
        return MailCatalogEntry(
            id=mail_id, message_key=f"erfunden{mail_id}@example.org", date=date, from_name="", from_addr=sender,
            from_domain=sender.rpartition("@")[2], to_addrs=to, subject=subject, attachment_count=0,
            finance_class=finance, places=() if deleted else ((account, folder),), deleted=deleted, parse_error=None)

    @classmethod
    def own(cls, subject: str, to: str, date: str = "2026-01-12T10:00:00", **kw) -> MailCatalogEntry:
        """a mail Gunnar wrote (copy in Sent)"""
        return cls.mail(subject, sender=GUNNAR, to=to, date=date, folder="Sent", **kw)

    @classmethod
    def plan(cls, entries, archived=(), addresses=(), rules: MailTextRules | None = None, **hold):
        rules = rules or cls.rules()
        return MailTextPlanner(rules, HoldBack(rules, **hold), AddressExclusion(addresses),
                               frozenset(archived)).plan(list(entries))
