"""The mails 'dokumente mailtexte' does not select, computed live from the mail index and the rules - nothing
is stored (they are not on the list 'nicht aufgenommen': thousands of order and shipping mails would bury
it). 'dokumente mailtexte --nicht-ausgewaehlt' shows them.

Counts: the reasons of the selection over the whole index (the run's own SelectionCounts, so the numbers
are the run's). Listed: the mails of ONE reason, newest first, inside since/until (the mail's date),
without
- mails that are part of a conversation (a companion of a selected mail): their text is in that
  conversation's document, or the conversation is held back and on the list - counted as in_conversation;
- for keine_regel, mails of the bulk senders ([massenabsender] domains of regeln/mailtexte.toml):
  already judged by the rules, not repeated - counted as mass_sender.
What remains of keine_regel is where a real letter by mail can hide: a mail no rule word matched."""
from __future__ import annotations

from datetime import date

from ...mail.mail_catalog_entry import MailCatalogEntry
from .mail_text_planner import MailTextPlanner
from .mail_text_selection import MailTextSelection
from .unselected_mail import UnselectedMail
from .unselected_mails import UnselectedMails


class UnselectedMailSurvey:
    def __init__(self, planner: MailTextPlanner):
        self.planner = planner          # without a window: every conversation of the index
        self.selection = planner.selection
        self.rules = planner.selection.rules

    def survey(self, entries: list[MailCatalogEntry], reason: str = MailTextSelection.NO_RULE,
               since: date | None = None, until: date | None = None) -> UnselectedMails:
        plan = self.planner.plan(entries)
        in_conversations = {i for c in (*plan.conversations, *(h.conversation for h in plan.held_back))
                            for i in c.mail_ids}
        mails, in_conversation, mass_sender = [], 0, 0
        for entry in entries:
            if self.selection.reason(entry, self.rules.is_own(entry)) != reason:
                continue
            if entry.id in in_conversations:
                in_conversation += 1
            elif reason == MailTextSelection.NO_RULE and self.rules.is_mass_sender(entry.from_domain):
                mass_sender += 1
            elif self._in_window(entry, since, until):
                mails.append(UnselectedMail.of(entry, reason))
        mails.sort(key=lambda m: (m.date or "", m.id), reverse=True)
        return UnselectedMails(counts=dict(plan.counts.by_reason), reason=reason, mails=mails,
                               in_conversation=in_conversation, mass_sender=mass_sender, since=since, until=until)

    @staticmethod
    def _in_window(entry: MailCatalogEntry, since: date | None, until: date | None) -> bool:
        if since is None and until is None:
            return True
        day = (entry.date or "")[:10]
        if not day:
            return False
        return (since is None or day >= since.isoformat()) and (until is None or day <= until.isoformat())
