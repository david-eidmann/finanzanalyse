"""'scan anmerkungen einlesen': checks a downloaded file against the current page cache and adds what is new to
the AnnotationStore (the caller saves). A page mark needs its page hash in the cache; its reference is kept when
it still names that page, else the first place of the hash is taken (noted). A document note needs the hash of
the first page it had. Unknown pages are reported, not stored; a mark already stored (same identity, whatever its
state) is counted as known - reading the same file twice adds nothing."""
from __future__ import annotations

from dataclasses import replace

from ..scan_error import ScanError
from .annotation import Annotation
from .annotation_file import AnnotationFile
from .annotation_import_outcome import AnnotationImportOutcome
from .annotation_store import AnnotationStore


class AnnotationImport:
    def __init__(self, places, stack_id: str):
        self.stack_id = stack_id
        self.refs: dict[str, str] = {p.ref: p.record.hash for p in places}
        self.first_ref: dict[str, str] = {}
        for p in places:
            self.first_ref.setdefault(p.record.hash, p.ref)

    def run(self, file: AnnotationFile, store: AnnotationStore, read_at: str) -> AnnotationImportOutcome:
        if file.stack != self.stack_id:
            raise ScanError(f"Anmerkungen {file.name}: gehören zu einem anderen Scan-Speicher (Stapel {file.stack!r}, "
                            f"hier {self.stack_id!r}) - die Datei stammt von einer anderen Prüfseite")
        outcome = AnnotationImportOutcome(file=file, repeated=store.file_read(file.sha256))
        known = store.identities()
        for annotation in file.annotations:
            annotation = self._placed(annotation, outcome)
            if annotation is None:
                continue
            if annotation.identity in known:
                outcome.known += 1
                continue
            known.add(annotation.identity)
            outcome.new.append(store.add(annotation))
        if outcome.repeated is None:
            store.note_file({"name": file.name, "sha256": file.sha256, "eingelesen": read_at, "neu": len(outcome.new),
                             "bekannt": outcome.known, "unbekannt": len(outcome.unknown) + len(file.problems)})
        return outcome

    def _placed(self, annotation: Annotation, outcome: AnnotationImportOutcome) -> Annotation | None:
        first = self.first_ref.get(annotation.page)
        what = (f"Seite {annotation.ref or '?'}" if annotation.target == "seite"
                else f"Dokument D{annotation.document if annotation.document is not None else '?'}")
        if first is None:
            outcome.unknown.append(f"{what} ({annotation.page[:12]}, {annotation.mark}): nicht im Seitenspeicher")
            return None
        if annotation.target == "dokument":
            return replace(annotation, ref="")
        if self.refs.get(annotation.ref) != annotation.page:
            outcome.notes.append(f"{what}: diese Seite liegt unter {first} - dort eingetragen")
            return replace(annotation, ref=first)
        return annotation
