"""The takeover ('papierkram dokumente uebernehmen'): the files of akten/<bereich>/<akte>/dokumente/ and
akten/_unsortiert/ as IntakeSources. The scheme name JJJJ-MM-TT_<art>_<kurztitel>.<ext> gives the
hints (date, title); the Akte and the <art> (except 'sonstiges') are presets; 'original' is the old
file name (akte.toml 'quelle' lines refer to it). Sources are never deleted (remove_after False):
removing them from git is Gunnar's step. Provenance: the file's path (a new document records it; an
existing sidecar is never changed by the takeover).

What the takeover passes over becomes an entry of the list 'nicht aufgenommen' (`not_filed`, the
command hands it to Intake.run as left_out), all 'ordnermuster': an ignored name in a document folder
(IgnoredNameEntry: temp_* and dot names; helper files silent), a sub-folder of a document folder
and the document folder of an Akte with an invalid key (once each, type 'ordner'), and what lies
where no document belongs - a file directly in akten/<bereich>/, a file or folder of an Akte beside
dokumente/ other than akte.toml and *.md notes (the layout of AkteTreeScanner, which 'akten sync'
reports as a problem). Sub-folders and invalid keys are named in the notes as well."""
from __future__ import annotations

from pathlib import Path

from ...contracts.akte_layout import AkteLayout
from ...contracts.akte_toml_reader import AkteTomlReader
from ..akte_tree_scanner import AkteTreeScanner
from ..akten_root import AktenRoot
from ..archive.document_store import DocumentStore
from ..archive.provenance import Provenance
from ..document_name import DocumentName
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from ..transcription.transcription_hints import TranscriptionHints
from .ignored_name_entry import IgnoredNameEntry
from .intake_presets import IntakePresets
from .intake_source import IntakeSource


class TakeoverScanner:
    NO_TAG_KIND = "sonstiges"
    NOTES_SUFFIX = ".md"

    def __init__(self, root: AktenRoot, local: bool = False):
        self.root = root
        self.local = local
        self.notes: list[str] = []
        self.not_filed: list[NotFiledEntry] = []     # passed over (see above) - Intake.run(left_out=...)

    def sources(self) -> list[IntakeSource]:
        if not self.root.path.is_dir():
            return []
        result = []
        for area in sorted(self.root.path.iterdir()):
            if not area.is_dir() or DocumentStore.is_ignored(area.name):
                continue
            if area.name == AkteLayout.UNSORTED:
                result += [self._source(f, None) for f in self._files(area)]
                continue
            for akte in sorted(area.iterdir()):
                if DocumentStore.is_ignored(akte.name):
                    continue
                if not akte.is_dir():
                    self._misplaced(akte, f"liegt direkt im Bereich - {AkteTreeScanner.TO_ARCHIVE} "
                                          "--akte <bereich>/<akte>'")
                    continue
                key = f"{area.name}/{akte.name}"
                self._beside_documents(akte, key)
                docs = akte / AkteLayout.DOCS_DIR
                if not docs.is_dir():
                    continue
                try:
                    AkteLayout.check_key(key)
                except ValueError as e:
                    text = f"nicht übernommen - {e}"
                    self.notes.append(f"{self._shown(docs)}: {text}")
                    self.not_filed.append(NotFiledEntry.folder(
                        docs, NotFiledReason.FOLDER_PATTERN, f"{text}; Akte umbenennen oder die Dateien mit "
                                                             "'papierkram dokumente intake <Ordner>' ablegen"))
                    continue
                result += [self._source(f, key) for f in self._files(docs)]
        return result

    def _beside_documents(self, akte: Path, key: str) -> None:
        """what lies in the Akte folder besides dokumente/, akte.toml and the *.md notes"""
        for entry in sorted(akte.iterdir()):
            if DocumentStore.is_ignored(entry.name) or entry.name == AkteLayout.DOCS_DIR:
                continue
            if entry.is_dir() or (entry.name != AkteTomlReader.FILE_NAME
                                  and entry.suffix.lower() != self.NOTES_SUFFIX):
                self._misplaced(entry, f"liegt neben dokumente/ - {AkteTreeScanner.TO_ARCHIVE} --akte {key}'")

    def _misplaced(self, path: Path, text: str) -> None:
        text = f"wird nicht übernommen, {text}"
        if path.is_dir():
            self.not_filed.append(NotFiledEntry.folder(path, NotFiledReason.FOLDER_PATTERN, text))
        else:
            self.not_filed.append(NotFiledEntry.of_path(None, path, NotFiledReason.FOLDER_PATTERN, text))

    def _files(self, folder: Path) -> list[Path]:
        files = []
        for entry in sorted(folder.iterdir()):
            if DocumentStore.is_ignored(entry.name):
                ignored = IgnoredNameEntry.of(entry, None)
                if ignored is not None:
                    self.not_filed.append(ignored)
                continue
            if entry.is_dir():
                text = "Unterordner werden nicht übernommen"
                self.notes.append(f"{self._shown(entry)}/: {text}")
                self.not_filed.append(NotFiledEntry.folder(
                    entry, NotFiledReason.FOLDER_PATTERN,
                    f"{text} - die Dateien mit 'papierkram dokumente intake <Ordner> --akte <bereich>/<akte>' ablegen"))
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
