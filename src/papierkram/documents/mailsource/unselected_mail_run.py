"""'dokumente mailtexte --nicht-ausgewaehlt' and the count line of 'dokumente nicht-aufgenommen': the mails
the mail-text selection leaves out, computed live (UnselectedMailSurvey) from the mail index (only read),
regeln/mailtexte.toml, the shared mailboxes ([mail] ohne_adresse), the folders without post ([mail] ohne_ordner)
and the archived attachments (as 'dokumente mailtexte' selects) - nothing is written, no lock, nothing sent."""
from __future__ import annotations

from ...mail.mail_catalog import MailCatalog
from ...mail.mail_context import MailContext
from ..archive.archive_session import ArchiveSession
from ..intake.source_rules import SourceRules
from ..mailtext.hold_back import HoldBack
from ..mailtext.mail_text_planner import MailTextPlanner
from ..mailtext.mail_text_rules import MailTextRules
from ..mailtext.mail_text_selection import MailTextSelection
from ..mailtext.unselected_mail_survey import UnselectedMailSurvey
from ..mailtext.unselected_mails import UnselectedMails
from .address_exclusion import AddressExclusion
from .folder_exclusion import FolderExclusion


class UnselectedMailRun:
    def __init__(self, ctx):
        self.ctx = ctx

    def survey(self, reason: str = MailTextSelection.NO_RULE, since: str | None = None,
               until: str | None = None) -> UnselectedMails:
        """raises the mail module's MailError when there is no mail index yet (before anything else)"""
        first, last = MailTextPlanner._day(since, "--since"), MailTextPlanner._day(until, "--until")
        with MailContext(self.ctx).open_index() as index:
            rules = MailTextRules.load(self.ctx)
            repo = ArchiveSession(self.ctx, quiet=True).repo
            sources = SourceRules.load(self.ctx)
            planner = MailTextPlanner(rules, HoldBack(rules),                 # no window: every conversation
                                      AddressExclusion(sources.excluded_addresses),
                                      FolderExclusion(sources.excluded_mail_folders), repo.mail_attachment_keys())
            return UnselectedMailSurvey(planner).survey(MailCatalog(index).entries(), reason, first, last)

    def counts(self) -> dict[str, int]:
        """the reason counts alone (the list's summary)"""
        return self.survey().counts
