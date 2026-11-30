"""Spreads a hold-back to the conversations that carry the held text onward, failing closed.

A conversation key holds the counterpart, so a held mail that Gunnar forwards to a third party
('WG: <same subject>') lands in another conversation - with the held text in its body. A conversation
of the same subject (without prefixes, casefolded, not empty) is caught when one of its mails is
evidence of carrying a held mail h onward (the catalog has no bodies, so the evidence is the header):
- it is dated from h on and at most [gespraech] pause_tage after h (no readable date: counts), and
- it is a forward (WG:/Fw:/Fwd:/Wtr:, also behind Re:) written by Gunnar (every mail of the index is
  his to forward, also one of a shared mailbox he reads), by a party of h (sender or recipient) or - for
  an address-excluded h - by someone at the domain of that shared mailbox; or
- it is a reply (Re:/AW:/Antw:) that has a party of h other than its own sender among its parties.
So a generic subject ('Rechnung') with another shop is not caught: Gunnar's 'Re: Rechnung' to shop B
shares no party with shop A's held mail except Gunnar himself. A forward of the same subject by
Gunnar within the pause is caught (over-holding is the harmless side).
Caught conversations keep the handle and pattern of the hold, with through_subject set, and spread
further themselves. The address-excluded mails ([mail] ohne_adresse) are sources too, with the handle
'adresse' (pattern = the address, origin regeln); it wins over every other handle, because the content
of a shared mailbox is archived by no path (not even locally)."""
from __future__ import annotations

import dataclasses
from collections import defaultdict, deque

from ..mailsource.address_exclusion import AddressExclusion
from .conversation import Conversation
from .conversation_member import ConversationMember
from .held_back import HeldBack
from .mail_text_rules import MailTextRules
from .subject_line import SubjectLine

RULES = "regeln"


class ConversationHoldSpread:
    def __init__(self, rules: MailTextRules):
        self.pause_days = rules.pause_days

    def spread(self, conversations: list[Conversation], direct: dict[int, HeldBack],
               dropped: list[tuple[ConversationMember, str]]) -> dict[int, HeldBack]:
        """index in conversations -> HeldBack: the direct hits, the address holds and what spreads from both"""
        by_subject: dict[str, list[int]] = defaultdict(list)
        for index, conversation in enumerate(conversations):
            if conversation.subject.strip():
                by_subject[conversation.subject.casefold()].append(index)
        held: dict[int, HeldBack] = {}
        if conversations:
            sources = [(SubjectLine(m.entry.subject).key, (m,),
                        HeldBack(conversations[0], HeldBack.ADDRESS, address, RULES)) for m, address in dropped]
            self._walk(conversations, by_subject, sources, held, overrides=True)
        for index, hit in direct.items():
            held.setdefault(index, hit)
        sources = [(conversations[i].subject.casefold(), conversations[i].members, hit) for i, hit in direct.items()]
        self._walk(conversations, by_subject, sources, held, overrides=False)
        return held

    def _walk(self, conversations, by_subject, sources, held: dict[int, HeldBack], overrides: bool) -> None:
        queue = deque(s for s in sources if s[0].strip())
        while queue:
            subject, held_mails, hit = queue.popleft()
            for index in by_subject.get(subject, ()):
                current = held.get(index)
                if current is not None and (not overrides or current.handle == HeldBack.ADDRESS):
                    continue
                insider = hit.pattern.rpartition("@")[2].casefold() if hit.handle == HeldBack.ADDRESS else ""
                if not any(self.carries(m, h, insider) for m in conversations[index].members for h in held_mails):
                    continue
                held[index] = dataclasses.replace(hit, conversation=conversations[index], through_subject=subject)
                queue.append((subject, conversations[index].members, hit))

    def carries(self, mail: ConversationMember, held: ConversationMember, insider: str = "") -> bool:
        """mail is evidence of carrying the held mail onward (see the module docstring); insider = the
        domain of an excluded shared mailbox (its organisation reads the box)"""
        if mail.entry.id == held.entry.id:
            return False
        if mail.when is not None and held.when is not None:
            days = (mail.when - held.when).total_seconds() / 86400
            if days < 0 or days > self.pause_days:
                return False
        subject = SubjectLine(mail.entry.subject)
        held_parties = self.parties(held)
        sender = MailTextRules.fold(mail.entry.from_addr)
        if subject.is_forward:
            return (mail.own or sender in held_parties
                    or bool(insider and sender.rpartition("@")[2] == insider))
        if subject.is_reply:
            return bool((self.parties(mail) - {sender}) & held_parties)
        return False

    @staticmethod
    def parties(member: ConversationMember) -> set[str]:
        entry = member.entry
        found = AddressExclusion.ADDRESS.findall(f"{entry.from_addr} {entry.to_addrs or ''}")
        return {MailTextRules.fold(a) for a in found}
