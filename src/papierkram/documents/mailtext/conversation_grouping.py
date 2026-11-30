"""Seeds and their companions into conversations (one document each).

Key = (subject without prefixes, casefolded; counterpart). The counterpart is the base domain of the
other side (the sender, or the first recipient of a mail Gunnar wrote) - the whole address at a
private mailbox domain ([gespraech] postfach_domains). An empty subject is never grouped. The mails of a
key are chained by date and cut at a pause of more than [gespraech] pause_tage days; inside a chain a
mail WITHOUT a reply/forward prefix starts a new conversation, prefixed mails continue it (deliberate
deviation from the study, which joined a whole chain once it held one reply - that glued monthly
invoices together). Members are the seeds plus the companions: pool mails that are not seeds with the
same key inside the conversation. A conversation needs at least one seed.

study_count() counts documents by the study's own rule (for comparison with its numbers)."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime

from ..mailsource.address_exclusion import AddressExclusion
from .conversation import Conversation
from .conversation_member import ConversationMember
from .mail_text_rules import MailTextRules
from .subject_line import SubjectLine


class ConversationGrouping:
    STUDY_RECIPIENT_DOMAIN = re.compile(r"@([\w.-]+)")

    def __init__(self, rules: MailTextRules):
        self.rules = rules

    # --- the counterpart -----------------------------------------------------------------------------
    @staticmethod
    def base_domain(domain: str) -> str:
        return ".".join((domain or "").split(".")[-2:])

    def counterpart(self, member: ConversationMember) -> str:
        entry = member.entry
        if member.own:
            found = AddressExclusion.ADDRESS.findall(entry.to_addrs or "")
            address = found[0] if found else ""
        else:
            address = entry.from_addr or ""
        address = MailTextRules.fold(address)
        domain = address.rpartition("@")[2] if "@" in address else MailTextRules.fold(entry.from_domain or "")
        if member.own and not address:
            domain = ""
        if domain in self.rules.mailbox_domains:
            return address
        return self.base_domain(domain)

    def key(self, member: ConversationMember) -> tuple[str, str] | None:
        subject = SubjectLine(member.entry.subject).key
        return (subject, self.counterpart(member)) if subject else None

    # --- grouping ------------------------------------------------------------------------------------
    def group(self, pool: list[ConversationMember]) -> list[Conversation]:
        """the conversations of the pool's seeds (unordered); pool = seeds and possible companions"""
        conversations: list[Conversation] = []
        by_key: dict[tuple[str, str], list[ConversationMember]] = defaultdict(list)
        keys = []
        for member in pool:
            key = self.key(member)
            if key is None:
                if member.seed:
                    conversations.append(self._conversation([member], key))
                continue
            keys.append((member, key))
        seed_keys = {key for member, key in keys if member.seed}
        for member, key in keys:
            if key in seed_keys:
                by_key[key].append(member)
        for key, members in by_key.items():
            for chunk in self._chunks(sorted(members, key=lambda m: m.sort_key), reply_continues=True):
                if any(m.seed for m in chunk):
                    conversations.append(self._conversation(chunk, key))
        return conversations

    def _chunks(self, members: list[ConversationMember], reply_continues: bool) -> list[list[ConversationMember]]:
        """cut at pauses > pause_tage; with reply_continues also before every mail without a prefix"""
        chunks: list[list[ConversationMember]] = []
        for member in members:
            if chunks and not self._gap(chunks[-1][-1].when, member.when) and (
                    not reply_continues or SubjectLine(member.entry.subject).is_reply):
                chunks[-1].append(member)
            else:
                chunks.append([member])
        return chunks

    def _gap(self, before: datetime | None, after: datetime | None) -> bool:
        if before is None or after is None:
            return False
        return (after - before).days > self.rules.pause_days

    def _conversation(self, members: list[ConversationMember], key: tuple[str, str] | None) -> Conversation:
        counterpart = key[1] if key else self.counterpart(members[0])
        return Conversation(members=tuple(members), subject=SubjectLine(members[0].entry.subject).bare,
                            counterpart=counterpart)

    # --- the study's rule ----------------------------------------------------------------------------
    def study_count(self, seeds: list[ConversationMember]) -> int:
        """documents by the study's rule: key (subject, base domain - no special cases), chains cut at
        pauses; a chain of >= 2 mails with a reply or an own mail is one document, every other mail one"""
        groups: dict[tuple[str, str], list[ConversationMember]] = defaultdict(list)
        for member in seeds:
            if member.own:
                found = self.STUDY_RECIPIENT_DOMAIN.search(member.entry.to_addrs or "")
                other = self.base_domain(found.group(1)) if found else ""
            else:
                other = self.base_domain(member.entry.from_domain)
            groups[(SubjectLine(member.entry.subject).key, other)].append(member)
        documents = len(seeds)
        for members in groups.values():
            for chunk in self._chunks(sorted(members, key=lambda m: m.sort_key), reply_continues=False):
                if len(chunk) > 1 and any(m.own or SubjectLine(m.entry.subject).is_reply for m in chunk):
                    documents -= len(chunk) - 1
        return documents
