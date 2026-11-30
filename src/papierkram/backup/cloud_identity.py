"""Identity of the cloud backup folder: protects against writing backups to the wrong volume.

If the configured cloud path (e.g. G:\\My Drive\\backups\\finanzanalyse) shows a different or
empty volume - Google Drive not started, another drive under the same letter - a backup run would
otherwise silently start a fresh backup folder there. Therefore the first cloud backup writes a
random id into <cloud_dir>/cloud_id.txt and into state.toml ([backup] cloud_id, plus the cloud_dir
it belongs to; nothing secret). settings.toml is Gunnar's and never written. Every later run
checks both:

    local id   folder                        run                      run --adopt-cloud
    set        marker == id                  ok                       ok
    set        folder missing                refused                  folder created, marker = id
    set        exists, no marker             refused                  marker = id
    set        marker != id                  refused                  id = marker (settings)
    empty      folder missing / empty        created, new id          same
    empty      marker present                id = marker, note        same
    empty      files but no marker           refused                  new id written

An empty local id means this installation never wrote to a cloud folder (or settings.toml now
names another cloud_dir than the one the stored id belongs to: a deliberate new target); a folder with a marker is then an existing backup folder of the
same key (recipient.txt is checked afterwards), so it is taken over. The missing drive itself is
refused earlier by BackupService.cloud_root. The marker file is written before state.toml: a
crash in between leaves 'empty local id, marker present', which the next run repairs.

Transition (the one place for it, cloud_id property): older installations kept the id as
[backup] cloud_id in settings.toml. When state.toml has none and settings.toml has one, it is
taken over into state.toml once (with the current cloud_dir) and a note tells Gunnar he may delete
the line; two different ids are an error naming both files. The line is then ignored - and never
rewritten by the program. Notes are collected in .notes for whoever shows output."""
from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.config import Config
from ..core.errors import BackupError
from ..core.machine_state import MachineState
from .backup_layout import BackupLayout

log = logging.getLogger("papierkram.backup.cloud_identity")

ADOPT_HINT = "Ist er es doch (bewusst neu oder umgezogen): 'papierkram backup run --adopt-cloud'."


class CloudIdentity:
    OWNER = "backup"

    def __init__(self, layout: BackupLayout, config: Config, state: MachineState, settings_path: Path):
        self.layout = layout
        self.config = config
        self.state = state
        self.settings_path = Path(settings_path)
        self.notes: list[str] = []
        self.changed = False  # state.toml was written by this object (the day's copy needs refreshing)

    @property
    def cloud_id(self) -> str:
        """this installation's id of the cloud folder ('' = none yet / another cloud_dir than the
        one it was learnt for); performs the one-time takeover from settings.toml"""
        stored = self.state.get(self.OWNER, "cloud_id", "")
        legacy = self.config.backup_legacy_cloud_id
        if stored and not Config.CLOUD_ID.fullmatch(str(stored)):
            raise BackupError(f"{self.state.path}: [backup] cloud_id = {stored!r}: 32 Hex-Zeichen "
                              "erwartet (die Datei nicht von Hand ändern; im Zweifel die Zeile löschen)")
        if not stored:
            if not legacy:
                return ""
            self._store(legacy, taken_from_settings=legacy)
            self.notes.append(f"Gunnar, die Kennung des Cloud-Ordners steht jetzt in {self.state.path.name}; "
                              f"die Zeile cloud_id in {self.settings_path.name} wird nicht mehr gelesen - "
                              "du kannst sie löschen (das Programm ändert die Datei nicht).")
            return legacy
        if legacy and legacy not in (stored, self.state.get(self.OWNER, "settings_cloud_id", "")):
            raise BackupError(f"Zwei verschiedene Kennungen des Cloud-Ordners: {legacy[:8]}… in "
                              f"{self.settings_path} und {str(stored)[:8]}… in {self.state.path}. "
                              f"Die Zeile cloud_id in {self.settings_path.name} löschen (gilt nur noch "
                              f"{self.state.path.name}) - oder auch diese, wenn die Kennung neu "
                              "gelernt werden soll ('papierkram backup run --adopt-cloud').")
        known_dir = self.state.get(self.OWNER, "cloud_dir", "")
        if known_dir and os.path.normcase(known_dir) != os.path.normcase(self.config.backup_cloud_dir):
            return ""  # settings.toml names another folder: a new target, learnt anew
        return stored

    def settle(self) -> list[str]:
        """run the one-time takeover now (AppContext does, so every command settles it) and hand
        out the notes for Gunnar"""
        self.cloud_id
        notes, self.notes = self.notes, []
        return notes

    def _store(self, cloud_id: str, taken_from_settings: str | None = None) -> None:
        """settings_cloud_id remembers which settings.toml line was taken over, so that the old
        line stays harmless (ignored) when the id later changes (another folder, --adopt-cloud)"""
        self.changed = True
        values = {"cloud_id": cloud_id, "cloud_dir": self.config.backup_cloud_dir}
        if taken_from_settings:
            values["settings_cloud_id"] = taken_from_settings
        self.state.update(self.OWNER, **values)

    def marker(self) -> str | None:
        """the id stored in the cloud folder, None without marker; an unreadable or malformed
        marker counts as a foreign one ('?')"""
        path = self.layout.cloud_marker
        if not path.is_file():
            return None
        try:
            text = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            return "?"
        return text if Config.CLOUD_ID.fullmatch(text) else "?"

    def problem(self) -> str | None:
        """for verify: why the cloud folder is not the one this installation backs up to"""
        local, found = self.cloud_id, self.marker()
        if not local:
            return None if found else "Kennung cloud_id.txt fehlt (erst nach der nächsten Sicherung da)"
        if found is None:
            return f"Kennung cloud_id.txt fehlt (erwartet {local[:8]}…) - falsches Laufwerk oder Ordner?"
        if found != local:
            return f"Kennung {found[:8]}… passt nicht zu {local[:8]}… aus state.toml - anderer Ordner?"
        return None

    def claim(self, root: Path, adopt: bool = False) -> str | None:
        """make sure root is this installation's backup folder (creating it on first use);
        raises BackupError when it is not and adopt is False; returns a note for Gunnar or None"""
        local, exists = self.cloud_id, root.is_dir()
        found = self.marker() if exists else None
        if local and found == local:
            return None
        if not local and found is not None and found != "?":
            self._remember(found)
            return f"Cloud-Ordner {root} enthält schon Sicherungen (Kennung {found[:8]}…) - übernommen."
        if not adopt:
            self._refuse(root, local, exists, found)
        if found is not None and found != "?":  # adopt a foreign marker: the folder keeps its id
            self._remember(found)
            return f"Cloud-Ordner {root} mit Kennung {found[:8]}… bewusst übernommen."
        new = local or secrets.token_hex(16)
        root.mkdir(parents=True, exist_ok=True)
        AtomicWriter(self.layout.cloud_marker).write_text(new + "\n")
        self._remember(new)
        log.info("cloud folder %s marked with id %s", root, new)
        return f"Cloud-Ordner {root} bewusst als Sicherungsziel übernommen." if adopt else None

    def _refuse(self, root: Path, local: str, exists: bool, found: str | None) -> None:
        if not local:
            if not exists or not any(root.iterdir()):
                return  # first use: a new or empty folder - nothing to refuse
            raise BackupError(f"Der Cloud-Ordner {root} enthält schon Dateien, aber keine Kennung "
                              f"cloud_id.txt - ist das wirklich der Sicherungsordner? {ADOPT_HINT}")
        if not exists:
            raise BackupError(f"Der Cloud-Ordner {root} fehlt, obwohl schon dorthin gesichert wurde "
                              f"(Kennung {local[:8]}…) - ist Google Drive gestartet und das richtige "
                              f"Laufwerk verbunden? Es wird kein neuer Ordner angelegt. {ADOPT_HINT}")
        if found is None:
            raise BackupError(f"Im Cloud-Ordner {root} fehlt die Kennung cloud_id.txt (erwartet "
                              f"{local[:8]}…) - falsches Laufwerk oder ein anderer Ordner? {ADOPT_HINT}")
        raise BackupError(f"Der Cloud-Ordner {root} hat die Kennung {found[:8]}…, state.toml erwartet "
                          f"{local[:8]}… - ein anderer Sicherungsordner? {ADOPT_HINT}")

    def _remember(self, cloud_id: str) -> None:
        """store the id (and the folder it belongs to) in state.toml"""
        self._store(cloud_id)
