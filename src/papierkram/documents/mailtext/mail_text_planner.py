"""Plans one 'dokumente mailtexte' run from the mail catalog: selection (MailTextSelection) ->
conversations (ConversationGrouping) -> holding back over ALL conversations (HoldBack, then
ConversationHoldSpread: same subject as a held conversation or an address-excluded mail) -> the
window (since/until on the last mail's date, ids = index ids of any member). The counts describe the
whole selection.

Gunnar's private name list (ConversationNames, handle 'name': 'nur lokal') needs the mails read, so the
planner only names the conversations and a content check (the run's ConversationContentCheck) reads
and judges them: every conversation of the window not held back, plus every other not-held
conversation of the same subject (a hit there can spread into the window). Its hits spread like a hold
(ConversationHoldSpread: a forward of such a mail is local too), over the conversations not held back;
a hold back wins. They stay among the free conversations and are named in local_only: the run archives
them locally in the same run - all decided before anything is staged."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Callable, Iterable

from ...mail.mail_catalog_entry import MailCatalogEntry
from ..mailsource.address_exclusion import AddressExclusion
from ..mailsource.folder_exclusion import FolderExclusion
from .conversation import Conversation
from .conversation_grouping import ConversationGrouping
from .conversation_hold_spread import ConversationHoldSpread
from .held_back import HeldBack
from .hold_back import HoldBack
from .mail_text_error import MailTextError
from .mail_text_plan import MailTextPlan
from .mail_text_rules import MailTextRules
from .mail_text_selection import MailTextSelection
from .selection_counts import SelectionCounts


ContentCheck = Callable[[list[Conversation]], list[HeldBack | None]]   # one hit or None per conversation


class MailTextPlanner:
    def __init__(self, rules: MailTextRules, hold_back: HoldBack, addresses: AddressExclusion,
                 folders: FolderExclusion, archived_attachment_keys: frozenset[str], since: date | str | None = None,
                 until: date | str | None = None, ids: Iterable[int] = ()):
        self.selection = MailTextSelection(rules, addresses, folders, archived_attachment_keys)
        self.grouping = ConversationGrouping(rules)
        self.hold_back = hold_back
        self.spread = ConversationHoldSpread(rules)
        self.since = self._day(since, "--since")
        self.until = self._day(until, "--until")
        self.ids = frozenset(int(i) for i in ids)

    @staticmethod
    def _day(value: date | str | None, flag: str) -> date | None:
        if value is None or isinstance(value, date):
            return value
        try:
            return date.fromisoformat(value)
        except ValueError:
            raise MailTextError(f"{flag} {value!r}: Datum JJJJ-MM-TT erwartet") from None

    def plan(self, entries: list[MailCatalogEntry], content: ContentCheck | None = None) -> MailTextPlan:
        pool, reasons, dropped = self.selection.select(entries)
        seeds = [m for m in pool if m.seed]
        conversations = sorted(self.grouping.group(pool), key=self._last_mail, reverse=True)   # newest first
        counts = SelectionCounts(
            seeds=len(seeds), companions=sum(len(c.companions) for c in conversations),
            by_reason=dict(reasons.most_common()),
            by_account=dict(Counter(m.entry.account for m in seeds).most_common()),
            address_dropped=reasons.get(MailTextSelection.ADDRESS_DROPPED, 0),
            study_rule_documents=self.grouping.study_count(seeds),
            by_rule=dict(Counter(m.rule for m in seeds).most_common()))
        direct = {i: hit for i, c in enumerate(conversations) if (hit := self.hold_back.hit(c)) is not None}
        holds = self.spread.spread(conversations, direct, dropped)          # over all, before the window
        if content is not None:
            candidates = self._content_candidates(conversations, holds)
            found = {i: hit for i, hit in zip(candidates, content([conversations[i] for i in candidates]))
                     if hit is not None}
            local = {i: hit for i, hit in self.spread.spread(conversations, found, []).items() if i not in holds}
        else:
            local = {}
        free, held, local_only = [], [], []
        for index, conversation in enumerate(conversations):
            if not self._in_window(conversation):
                continue
            if index in holds:
                held.append(holds[index])
            else:
                free.append(conversation)
                if index in local:
                    local_only.append(local[index])
        return MailTextPlan(conversations=tuple(free), held_back=tuple(held), counts=counts,
                            unmatched_ids=self.hold_back.unmatched_ids(conversations), local_only=tuple(local_only))

    def _content_candidates(self, conversations: list[Conversation], holds: dict[int, HeldBack]) -> list[int]:
        """indexes: the not-held conversations of the window and the not-held ones sharing a subject with them"""
        window = {i for i, c in enumerate(conversations) if i not in holds and self._in_window(c)}
        subjects = {conversations[i].subject.casefold() for i in window if conversations[i].subject.strip()}
        return [i for i, c in enumerate(conversations)
                if i not in holds and (i in window or c.subject.casefold() in subjects)]

    @staticmethod
    def _last_mail(conversation: Conversation) -> tuple[str, int]:
        return max(m.sort_key for m in conversation.members)

    def _in_window(self, conversation: Conversation) -> bool:
        if self.ids and not self.ids.intersection(conversation.mail_ids):
            return False
        if self.since is None and self.until is None:
            return True
        last = conversation.last_date
        if last is None:
            return False
        return (self.since is None or last.date() >= self.since) and (self.until is None or last.date() <= self.until)
