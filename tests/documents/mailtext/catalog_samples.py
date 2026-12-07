"""Invented mail catalog entries and the shipped rules for the selection tests of 'dokumente mailtexte'."""
import itertools

from papierkram.core.data_dir import DataDir
from papierkram.documents.intake.source_rules import SourceRules
from papierkram.documents.mailsource.address_exclusion import AddressExclusion
from papierkram.documents.mailsource.folder_exclusion import FolderExclusion
from papierkram.documents.mailtext.hold_back import HoldBack
from papierkram.documents.mailtext.mail_text_planner import MailTextPlanner
from papierkram.documents.mailtext.mail_text_rules import MailTextRules
from papierkram.mail.mail_catalog_entry import MailCatalogEntry

GUNNAR = "gunnar@example.de"
RULES_FILE = DataDir.repo_root() / "regeln" / MailTextRules.FILE_NAME
SOURCES_FILE = DataDir.repo_root() / "regeln" / SourceRules.FILE_NAME


class CatalogSamples:
    _ids = itertools.count(1)

    @classmethod
    def rules(cls) -> MailTextRules:
        return MailTextRules.from_file(RULES_FILE)

    @classmethod
    def folders(cls) -> FolderExclusion:
        """the shipped folders without post ([mail] ohne_ordner of regeln/archivquellen.toml)"""
        return FolderExclusion(SourceRules.from_file(SOURCES_FILE).excluded_mail_folders)

    @classmethod
    def mail(cls, subject: str, sender: str = "service@laden.example", date: str = "2026-01-10T10:00:00",
             to: str = GUNNAR, folder: str = "INBOX", account: str = "imap.example.de", finance: str | None = None,
             deleted: bool = False, places: tuple[tuple[str, str], ...] | None = None) -> MailCatalogEntry:
        """places: every live copy (account, folder) - instead of the one in account/folder"""
        mail_id = next(cls._ids)
        if places is None:
            places = () if deleted else ((account, folder),)
        return MailCatalogEntry(
            id=mail_id, message_key=f"erfunden{mail_id}@example.org", date=date, from_name="", from_addr=sender,
            from_domain=sender.rpartition("@")[2], to_addrs=to, subject=subject, attachment_count=0,
            finance_class=finance, places=tuple(sorted(places)), deleted=not places, parse_error=None)

    @classmethod
    def own(cls, subject: str, to: str, date: str = "2026-01-12T10:00:00", **kw) -> MailCatalogEntry:
        """a mail Gunnar wrote (copy in Sent)"""
        return cls.mail(subject, sender=GUNNAR, to=to, date=date, folder="Sent", **kw)

    @classmethod
    def plan(cls, entries, archived=(), addresses=(), rules: MailTextRules | None = None, **hold):
        rules = rules or cls.rules()
        return MailTextPlanner(rules, HoldBack(rules, **hold), AddressExclusion(addresses), cls.folders(),
                               frozenset(archived)).plan(list(entries))
