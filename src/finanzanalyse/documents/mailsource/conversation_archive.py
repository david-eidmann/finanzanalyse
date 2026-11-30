"""Which conversations the archive already holds, by the message keys of the text origins
(document_origin kind mail with attachment '' - ArchiveRepository.mail_text_holders), one query for all
conversations of a run: see ConversationStanding for known / grown / new. Nothing is read from the mails
and nothing is rendered for this.

Known = every mail of the conversation is a text origin of SOME archived document (the union of the
documents sharing a mail with it) - not necessarily of one: a regrouping without a new mail (a separating
mail deleted in Thunderbird, a pause cut gone, pause_tage changed) joins two archived conversations into
one, and that one holds nothing the archive lacks; sending it again would pay twice for the same text.
The archived documents stay as they are (two documents, no link between them, neither changed). Only a
conversation with at least one mail outside every archived document is grown.

Removed = one of its mails was the text of a document Gunnar removed (removed: message key -> blocking
entry, RemovalRecord.blocked_mail_texts) - checked first: the removal is his decision about that
conversation, so neither the same bytes (the intake's sha256 check would catch those) nor a grown one
(new bytes) bring its text back."""
from __future__ import annotations

from typing import Iterable

from ..archive.archive_repository import ArchiveRepository
from ..mailtext.conversation import Conversation
from ..removal.removal_entry import RemovalEntry
from .conversation_standing import ConversationStanding


class ConversationArchive:
    def __init__(self, repo: ArchiveRepository, removed: dict[str, RemovalEntry] | None = None):
        self.repo = repo
        self.removed = removed or {}

    def classify(self, conversations: Iterable[Conversation]) -> list[ConversationStanding]:
        conversations = list(conversations)
        holders = self.repo.mail_text_holders(k for c in conversations for k in c.message_keys)
        sharing = [(c, self._sharing(c, holders)) for c in conversations]
        predecessors = sorted({sha for _, found in sharing for sha in found})
        akten = {d.sha256: d.akten for d in self.repo.by_shas(predecessors)}
        return [self._standing(c, found, akten) for c, found in sharing]

    @staticmethod
    def _sharing(conversation: Conversation, holders: dict[str, frozenset[str]]) -> dict[str, frozenset[str]]:
        keys = set(conversation.message_keys)
        return {sha: held for sha, held in holders.items() if keys & held}

    def _standing(self, conversation: Conversation, found: dict[str, frozenset[str]],
                  akten: dict[str, tuple[str, ...]]) -> ConversationStanding:
        removal = next((self.removed[k] for k in conversation.message_keys if k in self.removed), None)
        if removal is not None:
            return ConversationStanding(conversation, ConversationStanding.REMOVED, removal=removal)
        keys = set(conversation.message_keys)
        covered = set().union(*found.values()) if found else set()
        if found and keys <= covered:      # no mail the archive lacks: nothing new to say, nothing to pay
            holder = min(found, key=lambda sha: (-len(keys & found[sha]), sha))
            return ConversationStanding(conversation, ConversationStanding.KNOWN, holder=holder)
        if not found:
            return ConversationStanding(conversation, ConversationStanding.NEW)
        shas = tuple(sorted(found))
        inherited = tuple(dict.fromkeys(a for sha in shas for a in akten.get(sha, ())))
        return ConversationStanding(conversation, ConversationStanding.GROWN, predecessors=shas, akten=inherited)
