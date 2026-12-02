"""The store daten/dokumente/<jahr>/: originals byte-identical under '<datum>_<slug>_<hash8>.<ext>'
plus their sidecar '<stem>.md' (design sections 1 and 5).

The store never overwrites an original and deletes one only in remove() - Gunnar's explicit
'papierkram dokumente entfernen --ja' (documents.removal), never as a side effect. add() is the safe sequence: copy the original
(AtomicWriter), re-hash the stored copy against header.id (mismatch: the copy goes, error), write the
sidecar, read it back. An original with the same hash left by an interrupted add is reused; a
*different* file under the target name is an error. rewrite() replaces only the sidecar, atomically,
and refuses when the sidecar changed on disk since it was read (a hand edit is never lost)."""
from __future__ import annotations

import contextlib
import logging
from pathlib import Path
from typing import Callable, Iterator

from ...core.atomic_writer import AtomicWriter
from ...core.data_dir import DataDir
from ...core.file_hash import FileHash
from ...core.ignored_file_name import IgnoredFileName
from ..notfiled.exclusion_record import ExclusionRecord
from ..removal.removal_record import RemovalRecord
from .archive_problem import ArchiveProblem
from .archive_store_error import ArchiveStoreError
from .document_header import DocumentHeader
from .sidecar import Sidecar
from .sidecar_error import SidecarError
from .store_item import StoreItem
from .store_listing import StoreListing
from .store_slot import StoreSlot
from .stored_document import StoredDocument
from .stored_name import StoredName

log = logging.getLogger("papierkram.documents.archive.store")


class DocumentStore:
    RECORDS = (RemovalRecord.FILE_NAME, ExclusionRecord.FILE_NAME)     # files that live next to the year folders

    def __init__(self, data_dir: DataDir):
        self.data_dir = data_dir
        self.root = data_dir.documents

    # --- names ---------------------------------------------------------------------------------------
    @staticmethod
    def is_ignored(name: str) -> bool:
        return IgnoredFileName.is_ignored(name)

    def index_path(self, path: Path) -> str:
        return path.relative_to(self.data_dir.root).as_posix()

    def path_of(self, index_path: str) -> Path:
        return self.data_dir.root.joinpath(*index_path.split("/"))

    def target(self, name: StoredName) -> Path:
        return self.root / name.year / name.file_name

    # --- reading -------------------------------------------------------------------------------------
    def listing(self) -> StoreListing:
        """sidecar/original pairs in name order, and every file that does not fit"""
        result = StoreListing()
        if not self.root.is_dir():
            return result
        for entry in sorted(self.root.iterdir()):
            if self._skip(entry, result) or (entry.name in self.RECORDS and entry.is_file()):
                continue        # the removal and exclusion records live here, next to the year folders
            if entry.is_dir() and len(entry.name) == 4 and entry.name.isdigit():
                self._list_year(entry, result)
            else:
                result.problems.append(self._problem("name", entry, "gehört in einen Jahresordner"))
        return result

    def _list_year(self, folder: Path, result: StoreListing) -> None:
        sidecars: dict[str, tuple[StoredName, Path]] = {}
        originals: dict[str, list[tuple[StoredName, Path]]] = {}
        for entry in sorted(folder.iterdir()):
            if self._skip(entry, result):
                continue
            name = StoredName.parse(entry.name) if entry.is_file() else None
            if name is None:
                result.problems.append(self._problem("name", entry, "Name passt nicht zum Schema"))
            elif name.year != folder.name:
                result.problems.append(self._problem("name", entry, f"gehört in den Ordner {name.year}"))
            elif name.is_sidecar:
                sidecars[name.stem] = (name, entry)
            else:
                originals.setdefault(name.stem, []).append((name, entry))
        for stem, (_, sidecar) in sorted(sidecars.items()):
            found = originals.pop(stem, [])
            if not found:
                result.problems.append(self._problem("ohne_original", sidecar, "kein Original mit diesem Namen"))
                continue
            name, original = found[0]
            result.pairs.append((name, sidecar, original))
            for _, extra in found[1:]:
                result.problems.append(self._problem("name", extra, f"zweites Original zu {sidecar.name}"))
        for found in originals.values():
            for _, original in found:
                result.problems.append(self._problem("ohne_begleitdatei", original, "keine .md daneben"))

    def _skip(self, entry: Path, result: StoreListing) -> bool:
        """ignored names; temp_* files are remembered (left over by a killed write, see reindex)"""
        if IgnoredFileName.is_temp(entry.name):
            result.temp_files.append(entry)
        return self.is_ignored(entry.name)

    def walk(self, known: Callable[[StoreSlot], str | None] | None = None) -> Iterator[StoreItem]:
        """every pair in name order: read (or, when known(slot) returns its id, taken as unchanged),
        then checked - id matches hash8 of the name, first sidecar of an id wins"""
        seen: dict[str, str] = {}
        for name, sidecar_path, original_path in self.listing().pairs:
            slot = self._slot(name, sidecar_path, original_path)
            known_id = known(slot) if known is not None else None
            if known_id is not None:
                item = StoreItem(slot, known_id=known_id)
            else:
                try:
                    item = StoreItem(slot, document=self._document(slot))
                except SidecarError as e:
                    yield StoreItem(slot, problem=self._problem("begleitdatei", sidecar_path, str(e)))
                    continue
            sha = item.sha256
            if sha[:8] != name.hash8:
                yield StoreItem(slot, problem=self._problem(
                    "kennung", original_path, f"id beginnt mit {sha[:8]}, der Name mit {name.hash8}"))
            elif sha in seen:
                yield StoreItem(slot, problem=self._problem("doppelt", sidecar_path, f"id wie {seen[sha]}"))
            else:
                seen[sha] = slot.index_path
                yield item

    def documents(self) -> Iterator[StoredDocument]:
        """every document that can be indexed (problems are left out; see problems())"""
        for item in self.walk():
            if item.ok:
                yield item.document

    def problems(self) -> list[ArchiveProblem]:
        listing = self.listing().problems
        return listing + [item.problem for item in self.walk() if not item.ok]

    def find(self, sha256: str) -> StoredDocument | None:
        """the document with this id: by the hash8 in the file name, confirmed by the sidecar id"""
        if not self.root.is_dir() or len(sha256) != 64:
            return None
        for sidecar_path in sorted(self.root.glob(f"*/*_{sha256[:8]}.{StoredName.SIDECAR_EXT}")):
            original = self.original_of(sidecar_path)
            name = StoredName.parse(original.name) if original else None
            if name is None:
                continue
            slot = self._slot(name, sidecar_path, original)
            with contextlib.suppress(SidecarError):
                doc = self._document(slot)
                if doc.sha256 == sha256:
                    return doc
        return None

    def open(self, index_path: str) -> StoredDocument:
        """the document whose original lies at this index path (SidecarError if unreadable)"""
        original = self.path_of(index_path)
        name = StoredName.parse(original.name)
        sidecar_path = original.with_name(name.sidecar_name) if name else None
        if name is None or not original.is_file() or not sidecar_path.is_file():
            raise ArchiveStoreError(f"{index_path}: liegt nicht (mehr) im Archiv - 'papierkram dokumente reindex'")
        return self._document(self._slot(name, sidecar_path, original))

    def original_file(self, index_path: str) -> Path:
        """the original of an indexed document (its index path, ArchivedDocument.path) as an existing file,
        resolved and checked to lie inside the archive folder - never a sidecar, never anything outside
        (ArchiveStoreError otherwise). Nothing is opened."""
        name = StoredName.parse(index_path.replace("\\", "/").rsplit("/", 1)[-1])
        try:
            path = self.path_of(index_path).resolve(strict=True)
            root = self.root.resolve(strict=True)
        except (OSError, RuntimeError):
            raise ArchiveStoreError(f"{index_path}: Original liegt nicht (mehr) im Archiv - "
                                    "'papierkram dokumente reindex'") from None
        if not path.is_relative_to(root) or path == root:
            raise ArchiveStoreError(f"{index_path}: liegt nicht im Archivordner - nicht geöffnet")
        if name is None or name.is_sidecar or not path.is_file() or path.suffix.lower() == Sidecar.SUFFIX:
            raise ArchiveStoreError(f"{index_path}: ist kein Original des Archivs - nicht geöffnet")
        return path

    def stored(self, doc: StoredDocument) -> StoreSlot:
        """the slot of a document just read or written (for indexing that one document)"""
        return self._slot(StoredName.parse(doc.original_path.name), doc.sidecar_path, doc.original_path)

    def _slot(self, name: StoredName, sidecar_path: Path, original: Path) -> StoreSlot:
        return StoreSlot(name, sidecar_path, original, self.index_path(original), FileHash.sha256(sidecar_path),
                         original.stat().st_size)

    def _document(self, slot: StoreSlot) -> StoredDocument:
        return StoredDocument(Sidecar.read(slot.sidecar_path), slot.sidecar_path, slot.original_path,
                              slot.index_path, slot.sidecar_sha256)

    def original_of(self, sidecar_path: Path) -> Path | None:
        stem = sidecar_path.stem
        for candidate in sorted(sidecar_path.parent.glob(f"{stem}.*")):
            if candidate.suffix.lower() != Sidecar.SUFFIX and not self.is_ignored(candidate.name):
                return candidate
        return None

    def _problem(self, kind: str, path: Path, text: str) -> ArchiveProblem:
        return ArchiveProblem(kind, self.index_path(path), text)

    # --- writing -------------------------------------------------------------------------------------
    def add(self, source: Path, header: DocumentHeader, text: str, slug: str) -> StoredDocument:
        """store a new document: original first (verified), then its sidecar (read back)"""
        source = Path(source)
        sidecar = Sidecar(header, text)
        sidecar.checked_render()        # a header that cannot be written stops before the original is copied
        existing = self.find(header.id)
        if existing is not None:
            raise ArchiveStoreError(f"{source.name}: liegt schon im Archiv als {existing.index_path}")
        name = StoredName.build(header.name_date, slug, header.id, source.suffix)
        original = self._leftover_original(header.id)
        if original is None:
            original = self.target(name)
            if original.exists():
                if FileHash.sha256(original) != header.id:
                    raise ArchiveStoreError(f"{self.index_path(original)}: dort liegt schon eine andere Datei")
            else:
                AtomicWriter(original).copy_from(source)
                stored = FileHash.sha256(original)
                if stored != header.id:
                    original.unlink()
                    raise ArchiveStoreError(f"{source.name}: die Kopie im Archiv hat den Hash {stored[:8]}, "
                                            f"erwartet {header.hash8} - nichts gespeichert")
        else:
            log.info("reusing leftover original %s", original.name)
            name = StoredName.parse(original.name)
        sidecar_path = original.with_name(name.sidecar_name)
        if sidecar_path.exists():
            raise ArchiveStoreError(f"{self.index_path(sidecar_path)}: Begleitdatei existiert schon (nicht überschrieben)")
        sidecar.write(sidecar_path)
        return self._read_back(sidecar, sidecar_path, original)

    def rewrite(self, doc: StoredDocument, header: DocumentHeader, text: str | None = None) -> StoredDocument:
        """replace the sidecar of doc atomically; the id never changes"""
        if header.id != doc.sha256:
            raise ArchiveStoreError(f"{doc.index_path}: die id einer Begleitdatei ändert sich nie")
        if not doc.sidecar_path.is_file() or FileHash.sha256(doc.sidecar_path) != doc.sidecar_sha256:
            raise ArchiveStoreError(f"{self.index_path(doc.sidecar_path)}: wurde inzwischen geändert - "
                                    "bitte neu lesen, nichts geschrieben")
        sidecar = Sidecar(header, doc.text if text is None else text)
        sidecar.write(doc.sidecar_path)
        return self._read_back(sidecar, doc.sidecar_path, doc.original_path)

    def remove(self, doc: StoredDocument) -> None:
        """the one way a document leaves the store ('papierkram dokumente entfernen --ja', after its removal
        record is written): refused when the sidecar changed since it was read or the original is not
        the one of its id; then the sidecar goes (the document drops out of the index), then the original"""
        if not doc.sidecar_path.is_file() or FileHash.sha256(doc.sidecar_path) != doc.sidecar_sha256:
            raise ArchiveStoreError(f"{self.index_path(doc.sidecar_path)}: wurde inzwischen geändert - "
                                    "nichts entfernt")
        if not doc.original_path.is_file() or FileHash.sha256(doc.original_path) != doc.sha256:
            raise ArchiveStoreError(f"{doc.index_path}: Original fehlt oder passt nicht zur id - nichts entfernt")
        doc.sidecar_path.unlink()
        doc.original_path.unlink()
        log.info("removed %s and its sidecar", doc.index_path)

    def _read_back(self, sidecar: Sidecar, sidecar_path: Path, original: Path) -> StoredDocument:
        again = Sidecar.read(sidecar_path)
        if again != sidecar:
            raise ArchiveStoreError(f"{sidecar_path.name}: liest sich nach dem Schreiben anders zurück")
        return StoredDocument(again, sidecar_path, original, self.index_path(original),
                              FileHash.sha256(sidecar_path))

    def _leftover_original(self, sha256: str) -> Path | None:
        """an original with this content but no sidecar (an add interrupted after the copy)"""
        if not self.root.is_dir():
            return None
        for candidate in sorted(self.root.glob(f"*/*_{sha256[:8]}.*")):
            name = StoredName.parse(candidate.name)
            if (name is None or name.is_sidecar or name.year != candidate.parent.name
                    or candidate.with_name(name.sidecar_name).exists()):
                continue
            if FileHash.sha256(candidate) == sha256:
                return candidate
        return None
