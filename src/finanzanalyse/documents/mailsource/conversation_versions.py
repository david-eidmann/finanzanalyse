"""After a real 'dokumente mailtexte' run: a conversation that grew is a new document; the older documents
of the same conversation become its versions (design 6 step 5). Per conversation, among the archived
documents holding any of its mails as text: the one with the most mails is the main, and every other
whose text mails are ALL among the main's gets fassung_von = main (VersionLinker.link, reason
'Schriftwechsel fortgesetzt') - a pointer only, nothing merged, nothing hidden.

Runs over all selected conversations every time, so a crash between storing and linking heals on the
next run; a pair already linked is left alone (idempotent). A pair Gunnar separated (nicht_fassung_von,
'dubletten trennen') is respected: it stays unlinked and becomes a note, never an error of the run."""
from __future__ import annotations

import logging
from typing import Iterable

from ..archive.archive_session import ArchiveSession
from ..mailtext.conversation import Conversation
from ..versions.version_link import VersionLink
from ..versions.version_linker import VersionLinker
from ..versions.versions_error import VersionsError

log = logging.getLogger("finanzanalyse.documents.mailsource")


class ConversationVersions:
    REASON = "Schriftwechsel fortgesetzt"

    def __init__(self, session: ArchiveSession):
        self.session = session

    def reconcile(self, conversations: Iterable[Conversation]) -> tuple[list[VersionLink], list[str]]:
        """(links written, notes)"""
        conversations = list(conversations)
        repo = self.session.repo
        holders = repo.mail_text_holders(k for c in conversations for k in c.message_keys)
        if len(holders) < 2:
            return [], []
        docs = {d.sha256: d for d in repo.by_shas(sorted(holders))}
        linker = VersionLinker(self.session)
        links: list[VersionLink] = []
        notes: list[str] = []
        done: set[tuple[str, str]] = set()
        for conversation in conversations:
            keys = set(conversation.message_keys)
            related = {sha: held for sha, held in holders.items() if keys & held and sha in docs}
            if len(related) < 2:
                continue
            main = max(related, key=lambda sha: (len(related[sha]), str(docs[sha].received_on or ""), sha))
            for sha, held in sorted(related.items()):
                if sha == main or not held < related[main] or (main, sha) in done:
                    continue
                done.add((main, sha))
                if self._linked(docs, main, sha):
                    continue
                try:
                    written, _ = linker.link(main, sha, reason=self.REASON)
                except VersionsError as e:
                    log.info("conversation %r: %s not linked to %s (%s)", conversation.subject, sha[:8], main[:8], e)
                    notes.append(f"„{conversation.subject}“: {sha[:8]} nicht als Fassung von {main[:8]} verknüpft - "
                                 f"{str(e).removeprefix('Gunnar, ')}")
                    continue
                links += written
        return links, notes

    @staticmethod
    def _linked(docs: dict, main: str, version: str) -> bool:
        """version already points at main (or at the main main itself belongs to)"""
        current = docs[version].main_sha
        return bool(current) and current in (main, docs[main].main_sha)
