"""Where a conversation stands against the archive (ConversationArchive), judged by the message keys of
its text origins - never by bytes:
- known ('schon im Archiv'): ALL its mails are text origins of archived documents (one or several - a
  regrouping without a new mail; holder = the one holding most of them) - not rendered, not staged, never
  paid again, whatever its bytes would be now;
- grown ('gewachsen'): archived documents hold some of its mails (predecessors), at least one mail is in
  none of them;
- new ('neu'): no archived document holds any of its mails as text;
- removed ('entfernt'): a document Gunnar removed ('dokumente entfernen', a blocking entry of the removal
  record) held one of its mails as text - never rendered, staged or sent again, also not when it grew by
  a new mail since or with --lokal; only '--wiederzulassen' of that entry lets it in again. Wins over
  the other states.
akten: the Akten of the predecessors (preset for the grown conversation's new document)."""
from __future__ import annotations

from dataclasses import dataclass

from ..mailtext.conversation import Conversation
from ..removal.removal_entry import RemovalEntry


@dataclass(frozen=True)
class ConversationStanding:
    KNOWN, GROWN, NEW, REMOVED = "schon im Archiv", "gewachsen", "neu", "entfernt"

    conversation: Conversation
    state: str
    holder: str = ""                            # known: the archived document holding most of its mails
    predecessors: tuple[str, ...] = ()          # grown: ids of the archived documents sharing a mail
    akten: tuple[str, ...] = ()                 # grown: the predecessors' Akten
    removal: RemovalEntry | None = None         # removed: the entry of the removed document

    @property
    def taken(self) -> bool:
        """to be staged: new or grown"""
        return self.state in (self.NEW, self.GROWN)

    @property
    def known(self) -> bool:
        return self.state == self.KNOWN
