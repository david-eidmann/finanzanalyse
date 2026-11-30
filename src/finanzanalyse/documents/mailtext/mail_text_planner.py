"""Plans one 'dokumente mailtexte' run from the mail catalog: selection (MailTextSelection) ->
conversations (ConversationGrouping) -> holding back over ALL conversations (HoldBack, then
ConversationHoldSpread: same subject as a held conversation or an address-excluded mail) -> the
window (since/until on the last mail's date, ids = index ids of any member). The counts describe the
whole selection."""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Iterable

from ...mail.mail_catalog_entry import MailCatalogEntry
from ..mailsource.address_exclusion import AddressExclusion
from .conversation import Conversation
from .conversation_grouping import ConversationGrouping
from .conversation_hold_spread import ConversationHoldSpread
from .hold_back import HoldBack
from .mail_text_error import MailTextError
from .mail_text_plan import MailTextPlan
from .mail_text_rules import MailTextRules
from .mail_text_selection import MailTextSelection
from .selection_counts import SelectionCounts


class MailTextPlanner:
    def __init__(self, rules: MailTextRules, hold_back: HoldBack, addresses: AddressExclusion,
                 archived_attachment_keys: frozenset[str], since: date | str | None = None,
                 until: date | str | None = None, ids: Iterable[int] = ()):
        self.selection = MailTextSelection(rules, addresses, archived_attachment_keys)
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

    def plan(self, entries: list[MailCatalogEntry]) -> MailTextPlan:
        pool, reasons, dropped = self.selection.select(entries)
        seeds = [m for m in pool if m.seed]
        conversations = sorted(self.grouping.group(pool), key=self._last_mail, reverse=True)   # newest first
        counts = SelectionCounts(
            seeds=len(seeds), companions=sum(len(c.companions) for c in conversations),
            by_reason=dict(reasons.most_common()),
            by_account=dict(Counter(m.entry.account for m in seeds).most_common()),
            address_dropped=reasons.get(MailTextSelection.ADDRESS_DROPPED, 0),
            study_rule_documents=self.grouping.study_count(seeds))
        direct = {i: hit for i, c in enumerate(conversations) if (hit := self.hold_back.hit(c)) is not None}
        holds = self.spread.spread(conversations, direct, dropped)          # over all, before the window
        free, held = [], []
        for index, conversation in enumerate(conversations):
            if not self._in_window(conversation):
                continue
            if index in holds:
                held.append(holds[index])
            else:
                free.append(conversation)
        return MailTextPlan(conversations=tuple(free), held_back=tuple(held), counts=counts,
                            unmatched_ids=self.hold_back.unmatched_ids(conversations))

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
