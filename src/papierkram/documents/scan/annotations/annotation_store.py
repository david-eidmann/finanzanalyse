"""scan/anmerkungen.json: every mark read from a download of the review page, with origin, time and state, and
the files read (name, SHA-256, when, what they brought). Canonical JSON through ScanJson (AtomicWriter); read
strictly; a missing file is an empty store. Ids 'A<n>' are never reused."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from ..scan_error import ScanError
from ..scan_json import ScanJson
from .annotation import Annotation


class AnnotationStore:
    VERSION = 1
    KEYS = ("version", "naechste_nr", "anmerkungen", "dateien")
    FILE_KEYS = ("name", "sha256", "eingelesen", "neu", "bekannt", "unbekannt")

    def __init__(self, annotations=(), files=(), next_nr: int = 1):
        self.annotations: list[Annotation] = list(annotations)
        self.files: list[dict] = list(files)
        self.next_nr = max([next_nr] + [self._nr(a.id) + 1 for a in self.annotations])
        ids = [a.id for a in self.annotations]
        if len(set(ids)) != len(ids):
            raise ScanError("Anmerkungen: eine Kennung steht zweimal")

    @staticmethod
    def _nr(annotation_id: str) -> int:
        text = annotation_id.removeprefix("A")
        if not text.isdigit():
            raise ScanError(f"Anmerkung {annotation_id!r}: Kennung nicht in der Form A<Nr>")
        return int(text)

    # ---- queries
    def get(self, annotation_id: str) -> Annotation | None:
        wanted = annotation_id.strip().upper()
        return next((a for a in self.annotations if a.id == wanted), None)

    def require(self, annotation_ids) -> list[Annotation]:
        found, unknown = [], []
        for annotation_id in annotation_ids:
            annotation = self.get(annotation_id)
            (found if annotation else unknown).append(annotation or annotation_id)
        if unknown:
            raise ScanError("Anmerkung(en) " + ", ".join(unknown) + " gibt es nicht ('scan anmerkungen liste --alle')")
        return found

    def open(self) -> list[Annotation]:
        return [a for a in self.annotations if a.is_open]

    def identities(self) -> set[str]:
        return {a.identity for a in self.annotations}

    def file_read(self, sha256: str) -> dict | None:
        return next((f for f in self.files if f["sha256"] == sha256), None)

    # ---- changes
    def add(self, annotation: Annotation) -> Annotation:
        """with the next id; the caller checked the identity is new"""
        stored = replace(annotation, id=f"A{self.next_nr}")
        self.next_nr += 1
        self.annotations.append(stored)
        return stored

    def put(self, annotation: Annotation) -> None:
        self.annotations = [annotation if a.id == annotation.id else a for a in self.annotations]

    def note_file(self, entry: dict) -> None:
        ScanJson.fields(entry, self.FILE_KEYS, "Anmerkungen: Datei-Eintrag")
        self.files.append(entry)

    # ---- persistence
    def to_dict(self) -> dict:
        return {"version": self.VERSION, "naechste_nr": self.next_nr,
                "anmerkungen": [a.to_dict() for a in self.annotations], "dateien": list(self.files)}

    @classmethod
    def load(cls, path: Path) -> "AnnotationStore":
        if not Path(path).exists():
            return cls()
        data = ScanJson.fields(ScanJson.read(path), cls.KEYS, str(path))
        if data["version"] != cls.VERSION:
            raise ScanError(f"{path}: Version {data['version']!r} unbekannt")
        annotations = [Annotation.from_dict(a, f"{path}: Anmerkung {i + 1}") for i, a in enumerate(data["anmerkungen"])]
        files = [ScanJson.fields(f, cls.FILE_KEYS, f"{path}: Datei {i + 1}") for i, f in enumerate(data["dateien"])]
        return cls(annotations, files, data["naechste_nr"])

    def save(self, path: Path) -> Path:
        return ScanJson.write(path, self.to_dict())
