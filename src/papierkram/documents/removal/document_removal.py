"""Takes documents out of the archive ('papierkram dokumente entfernen'). plan() only reads (the preview);
remove() changes the archive, in this order, so that an interruption never loses the memory:

1. the removal record gets one entry per document (who, when, why, SHA-256 of original and sidecar,
   title, sender, date, Akten, provenance, version link, booking links) - from now on the intake leaves
   the content out;
2. version links are repaired (RemovalItem): the followers of a removed main document get the best
   remaining file as their main (MainChoice) - nothing keeps pointing at a removed file;
3. per document: its booking links (document_link) are dropped, the sidecar and then the original are
   deleted (DocumentStore.remove refuses a sidecar changed since it was read);
4. the index is refreshed (the rows of the removed files go; its Akten assignments end with the sidecar).
The caller holds the archive run lock."""
from __future__ import annotations

import datetime as dt
import getpass
import logging

from ..archive.archive_session import ArchiveSession
from ..archive.archived_document import ArchivedDocument
from ..archive.deadline_list import DeadlineList
from ..documents_error import DocumentsError
from ..repository import DocumentRepository
from ..versions.main_choice import MainChoice
from .removal_entry import RemovalEntry
from .removal_item import RemovalItem
from .removal_record import RemovalRecord

log = logging.getLogger("papierkram.documents.removal")


class DocumentRemoval:
    def __init__(self, session: ArchiveSession, today: dt.date):
        self.session = session
        self.today = today
        self.record = RemovalRecord(session.ctx.data_dir)

    def plan(self, documents: list[ArchivedDocument]) -> list[RemovalItem]:
        removing = {d.sha256 for d in documents}
        every = self.session.repo.all()
        links = DocumentRepository(self.session.ctx.database)
        items = []
        for d in documents:
            item = RemovalItem(d, deadlines=[e for e in DeadlineList.own_entries(d, self.today) if not e.closed],
                               links=links.links_of(d.sha256))
            item.followers = [x for x in every if x.version_of == d.sha256 and x.sha256 not in removing]
            if item.followers:
                item.new_main = MainChoice.of(item.followers)
            items.append(item)
        return items

    @staticmethod
    def user() -> str:
        try:
            return getpass.getuser()
        except (OSError, KeyError, ImportError):
            return "unbekannt"

    def remove(self, items: list[RemovalItem], reason: str, who: str, now: dt.datetime) -> list[RemovalEntry]:
        reason = reason.strip()
        if not reason:
            raise DocumentsError("Gunnar, ohne Grund (--grund TEXT) wird nichts entfernt")
        store = self.session.store
        stored = {item.sha256: store.open(item.document.path) for item in items}
        entries = [self._entry(item, stored[item.sha256], reason, who, now.replace(microsecond=0))
                   for item in items]
        self.record.add(entries)
        for item in items:
            self._repair_versions(item)
        db = self.session.ctx.database
        for item in items:
            with db.transaction():
                dropped = DocumentRepository(db).drop_links(item.sha256)
                store.remove(stored[item.sha256])
            log.info("removed %s (%d booking link(s) dropped): %s", item.document.path, dropped, reason)
        self.session.refresh()
        return entries

    def _repair_versions(self, item: RemovalItem) -> None:
        if item.new_main is None:
            return
        store = self.session.store
        for f in item.followers:
            doc = store.open(f.path)
            target = "" if f.sha256 == item.new_main.sha256 else item.new_main.sha256
            if doc.header.fassung_von != target:
                self.session.index_document(store.rewrite(doc, doc.header.replace(fassung_von=target)))
        log.info("versions of %s now under %s", item.sha256[:8], item.new_main.path)

    @staticmethod
    def _entry(item: RemovalItem, stored, reason: str, who: str, now: dt.datetime) -> RemovalEntry:
        h = stored.header
        links = tuple({k: v for k, v in (("datei", link["document_path"]), ("buchung", link["transaction_id"]),
                                         ("verknuepft_von", link["linked_by"]), ("abgelehnt", bool(link["rejected"])),
                                         ("notiz", link["note"])) if v is not None}
                      for link in item.links)
        return RemovalEntry(id=h.id, begleitdatei=stored.sidecar_sha256, datei=stored.index_path,
                            original=h.original, titel=h.titel, absender=h.absender, datum=h.datum,
                            eingang=h.eingang, grund=reason, entfernt_am=now, entfernt_von=who,
                            akten=tuple(h.akten), fassung_von=h.fassung_von, herkunft=tuple(h.herkunft),
                            buchungen=links)
