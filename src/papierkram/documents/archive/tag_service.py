"""Tag operations on the sidecars (the truth): add/remove on one document, rename across all
sidecars (= merge: every spelling of the old and of the new key becomes the one display form).
Every program write stores the display form (TagCatalog.display). A sidecar that cannot be read is
never rewritten; rename skips it and reports it. Refresh the index afterwards (ArchiveIndex)."""
from __future__ import annotations

from collections import Counter
from typing import Mapping

from .archived_document import ArchivedDocument
from .document_store import DocumentStore
from .tag_catalog import TagCatalog
from .tag_change import TagChange
from .tag_error import TagError
from .tag_key import TagKey


class TagService:
    def __init__(self, store: DocumentStore, catalog: TagCatalog, spellings: Mapping[str, Counter] | None = None):
        self.store = store
        self.catalog = catalog
        self.spellings = spellings or {}    # ArchiveRepository.tag_spellings()

    def add(self, index_path: str, tags: list[str]) -> TagChange:
        doc = self.store.open(index_path)
        current = list(doc.header.tags)
        keys = {TagKey.of(t) for t in current}
        change = TagChange()
        for tag in tags:
            key = TagKey.of(tag)
            if key in keys:
                change.unchanged.append(tag)
                continue
            name = self.catalog.display(tag, self.spellings)
            current.append(name)
            keys.add(key)
            change.changed.append(name)
        if change.changed:
            self.store.rewrite(doc, doc.header.replace(tags=current))
        return change

    def remove(self, index_path: str, tags: list[str]) -> TagChange:
        doc = self.store.open(index_path)
        drop = {TagKey.of(t): t for t in tags}
        change = TagChange()
        kept = []
        for tag in doc.header.tags:
            if TagKey.of(tag) in drop:
                change.changed.append(tag)
            else:
                kept.append(tag)
        present = {TagKey.of(t) for t in change.changed}
        change.unchanged = [t for k, t in drop.items() if k not in present]
        if change.changed:
            self.store.rewrite(doc, doc.header.replace(tags=kept))
        return change

    def rename(self, old: str, new: str) -> TagChange:
        """every tag with the key of old or new becomes the display form of new (catalogue name, else
        new as typed, trimmed and lower case); duplicates within a document merge into one"""
        old_key, new_key = TagKey.of(old), TagKey.of(new)
        state = {TagKey.of(ArchivedDocument.DONE_TAG), TagKey.of(ArchivedDocument.PAID_TAG)}
        if old_key != new_key and state & {old_key, new_key}:
            raise TagError(f"{old!r} -> {new!r}: 'erledigt' und 'bezahlt' schließen Fristen und Zahlungen und "
                           "werden nicht umbenannt - je Dokument 'papierkram dokumente tag add|remove'")
        entry = self.catalog.get(new)
        name = entry.name if entry else new.strip().lower()
        change = TagChange(display=name)
        for item in self.store.walk():
            if not item.ok:
                if item.problem.kind == "begleitdatei":
                    change.skipped.append(item.problem)
                continue
            doc = item.document
            tags, seen = [], set()
            for tag in doc.header.tags:
                key = TagKey.of(tag)
                if key in (old_key, new_key):
                    tag, key = name, new_key
                if key not in seen:
                    seen.add(key)
                    tags.append(tag)
            if tuple(tags) != doc.header.tags:
                self.store.rewrite(doc, doc.header.replace(tags=tags))
                change.changed.append(doc.index_path)
        return change
