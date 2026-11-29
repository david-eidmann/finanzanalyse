"""Turns 'where from' into IntakeSources: the drop zone daten/inbox/dokumente/ (API) and its
sub-folder lokal/ (never to the API), both moved; or explicit files, copied - unless they lie in the
drop zone (moved, lokal/ stays local) or are a mail extract with its JSON (moved, JSON removed).

Ignored as in the store: temp_* (a copy still running), dot files, desktop.ini, Thumbs.db. Other
sub-folders of the drop zone are not read but named in the notes."""
from __future__ import annotations

import dataclasses
import logging
from pathlib import Path

from ...core.data_dir import DataDir
from ..archive.document_store import DocumentStore
from ..documents_error import DocumentsError
from ..mail_inbox_item import MailInboxItem
from ..transcription.transcription_hints import TranscriptionHints
from .intake_presets import IntakePresets
from .intake_source import IntakeSource

log = logging.getLogger("finanzanalyse.documents.intake")


class SourceCollector:
    MAIL_DIR = "mail"

    def __init__(self, data_dir: DataDir, presets: IntakePresets | None = None, local: bool = False):
        self.data_dir = data_dir
        self.presets = presets or IntakePresets()
        self.local = local
        self.notes: list[str] = []

    @property
    def zone(self) -> Path:
        return self.data_dir.documents_inbox

    @property
    def local_zone(self) -> Path:
        return self.data_dir.documents_inbox_local

    def ensure_zone(self) -> None:
        """the intake creates both folders on its first run"""
        self.local_zone.mkdir(parents=True, exist_ok=True)

    # --- drop zone -----------------------------------------------------------------------------------
    def drop_zone(self) -> list[IntakeSource]:
        sources = []
        for folder, local in ((self.zone, self.local), (self.local_zone, True)):
            if not folder.is_dir():
                continue
            for entry in sorted(folder.iterdir()):
                if DocumentStore.is_ignored(entry.name):
                    continue
                if entry.is_dir():
                    if entry != self.local_zone:
                        self.notes.append(f"{self._shown(entry)}/: Unterordner werden nicht gelesen - "
                                          "Dateien direkt in den Eingang (oder nach lokal/) legen")
                    continue
                sources.append(self._zone_source(entry, local or folder == self.local_zone))
        return sources

    def _zone_source(self, path: Path, local: bool) -> IntakeSource:
        origin = IntakeSource.LOCAL_ZONE if path.parent == self.local_zone else IntakeSource.DROP_ZONE
        return IntakeSource(path, origin, local=local, remove_after=True, presets=self.presets)

    # --- explicit files ------------------------------------------------------------------------------
    def files(self, paths: list[str], move: bool = False) -> list[IntakeSource]:
        """explicit paths; move: delete the source after storing (akten add --verschieben)"""
        return [self.file(Path(p), move) for p in paths]

    def file(self, path: Path, move: bool = False, hints: TranscriptionHints | None = None) -> IntakeSource:
        path = Path(path)
        if path.is_dir():
            raise DocumentsError(f"{path}: ist ein Ordner - Dateien angeben (ohne Pfade: der Eingang)")
        resolved = path.resolve()
        if resolved.parent in (self.zone.resolve(), self.local_zone.resolve()):
            source = self._zone_source(resolved, self.local or resolved.parent == self.local_zone.resolve())
            return source if hints is None else self._with_hints(source, hints)
        if self._in_mail_inbox(resolved) and MailInboxItem.sidecar_of(resolved).is_file():
            return self.mail(MailInboxItem.load(resolved), hints)
        return IntakeSource(path, IntakeSource.FILE, local=self.local, remove_after=move,
                            hints=hints or TranscriptionHints(), presets=self.presets)

    def mail(self, item: MailInboxItem, hints: TranscriptionHints | None = None) -> IntakeSource:
        """a mail extract: hints from its JSON (given hints win), moved, JSON removed afterwards"""
        given = hints or TranscriptionHints()
        merged = TranscriptionHints(date=given.date or item.date, title=given.title or item.title_hint(),
                                    sender=given.sender, tags=given.tags, note=given.note or item.note())
        return IntakeSource(item.file, IntakeSource.MAIL, local=self.local, remove_after=True,
                            original_name=Path(item.original_name).name if item.original_name else "",
                            hints=merged, presets=self.presets, mail_item=item)

    def _in_mail_inbox(self, path: Path) -> bool:
        return (self.data_dir.inbox / self.MAIL_DIR).resolve() in path.parents

    @staticmethod
    def _with_hints(source: IntakeSource, hints: TranscriptionHints) -> IntakeSource:
        return dataclasses.replace(source, hints=hints)

    def _shown(self, path: Path) -> str:
        try:
            return path.relative_to(self.data_dir.root).as_posix()
        except ValueError:
            return str(path)
