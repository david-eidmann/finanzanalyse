"""The takeover ('papierkram dokumente uebernehmen'): the files of akten/<bereich>/<akte>/dokumente/ and
akten/_unsortiert/ as IntakeSources. The scheme name JJJJ-MM-TT_<art>_<kurztitel>.<ext> gives the
hints (date, title); the Akte and the <art> (except 'sonstiges') are presets; 'original' is the old
file name (akte.toml 'quelle' lines refer to it). Sources are never deleted (remove_after False):
removing them from git is Gunnar's step. Provenance: the file's path (a new document records it; an
existing sidecar is never changed by the takeover)."""
from __future__ import annotations

from pathlib import Path

from ...contracts.akte_layout import AkteLayout
from ..akten_root import AktenRoot
from ..archive.document_store import DocumentStore
from ..archive.provenance import Provenance
from ..document_name import DocumentName
from ..transcription.transcription_hints import TranscriptionHints
from .intake_presets import IntakePresets
from .intake_source import IntakeSource


class TakeoverScanner:
    NO_TAG_KIND = "sonstiges"

    def __init__(self, root: AktenRoot, local: bool = False):
        self.root = root
        self.local = local
        self.notes: list[str] = []

    def sources(self) -> list[IntakeSource]:
        if not self.root.path.is_dir():
            return []
        result = []
        for area in sorted(p for p in self.root.path.iterdir() if p.is_dir()):
            if area.name == AkteLayout.UNSORTED:
                result += [self._source(f, None) for f in self._files(area)]
                continue
            for akte in sorted(p for p in area.iterdir() if p.is_dir()):
                docs = akte / AkteLayout.DOCS_DIR
                if not docs.is_dir():
                    continue
                key = f"{area.name}/{akte.name}"
                try:
                    AkteLayout.check_key(key)
                except ValueError as e:
                    self.notes.append(f"{self._shown(docs)}: nicht übernommen - {e}")
                    continue
                result += [self._source(f, key) for f in self._files(docs)]
        return result

    def _files(self, folder: Path) -> list[Path]:
        files = []
        for entry in sorted(folder.iterdir()):
            if DocumentStore.is_ignored(entry.name):
                continue
            if entry.is_dir():
                self.notes.append(f"{self._shown(entry)}/: Unterordner werden nicht übernommen")
                continue
            files.append(entry)
        return files

    def _source(self, path: Path, akte: str | None) -> IntakeSource:
        try:
            name = DocumentName.parse(path.name)
        except ValueError:
            name = None
        hints = TranscriptionHints()
        tags: tuple[str, ...] = ()
        if name is not None:
            hints = TranscriptionHints(date=name.date, title=name.title.replace("-", " "))
            if name.kind != self.NO_TAG_KIND:
                tags = (name.kind,)
        presets = IntakePresets(akten=(akte,) if akte else (), tags=tags)
        return IntakeSource(path, IntakeSource.AKTE, local=self.local, remove_after=False, hints=hints,
                            presets=presets, provenance=Provenance.file(path))

    def _shown(self, path: Path) -> str:
        return self.root.index_path(path)
