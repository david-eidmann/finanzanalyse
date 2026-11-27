"""Identity of the cloud backup folder: protects against writing backups to the wrong volume.

If the configured cloud path (e.g. G:\\My Drive\\backups\\finanzanalyse) shows a different or
empty volume - Google Drive not started, another drive under the same letter - a backup run would
otherwise silently start a fresh backup folder there. Therefore the first cloud backup writes a
random id into <cloud_dir>/cloud_id.txt and into settings.toml ([backup] cloud_id; nothing
secret). Every later run checks both:

    local id   folder                        run                      run --adopt-cloud
    set        marker == id                  ok                       ok
    set        folder missing                refused                  folder created, marker = id
    set        exists, no marker             refused                  marker = id
    set        marker != id                  refused                  id = marker (settings)
    empty      folder missing / empty        created, new id          same
    empty      marker present                id = marker, note        same
    empty      files but no marker           refused                  new id written

An empty local id means this installation never wrote to a cloud folder (or 'init --cloud-dir'
pointed it to another one); a folder with a marker is then an existing backup folder of the
same key (recipient.txt is checked afterwards), so it is taken over. The missing drive itself is
refused earlier by BackupService.cloud_root. The marker file is written before settings.toml: a
crash in between leaves 'empty local id, marker present', which the next run repairs."""
from __future__ import annotations

import logging
import secrets
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.config import Config
from ..core.errors import BackupError
from .backup_layout import BackupLayout

log = logging.getLogger("finanzanalyse.backup.cloud_identity")

ADOPT_HINT = "Ist er es doch (bewusst neu oder umgezogen): 'finanz backup run --adopt-cloud'."


class CloudIdentity:
    def __init__(self, layout: BackupLayout, config: Config, settings_path: Path):
        self.layout = layout
        self.config = config
        self.settings_path = Path(settings_path)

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
        local, found = self.config.backup_cloud_id, self.marker()
        if not local:
            return None if found else "Kennung cloud_id.txt fehlt (erst nach der nächsten Sicherung da)"
        if found is None:
            return f"Kennung cloud_id.txt fehlt (erwartet {local[:8]}…) - falsches Laufwerk oder Ordner?"
        if found != local:
            return f"Kennung {found[:8]}… passt nicht zu {local[:8]}… aus settings.toml - anderer Ordner?"
        return None

    def claim(self, root: Path, adopt: bool = False) -> str | None:
        """make sure root is this installation's backup folder (creating it on first use);
        raises BackupError when it is not and adopt is False; returns a note for Gunnar or None"""
        local, exists = self.config.backup_cloud_id, root.is_dir()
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
        raise BackupError(f"Der Cloud-Ordner {root} hat die Kennung {found[:8]}…, settings.toml erwartet "
                          f"{local[:8]}… - ein anderer Sicherungsordner? {ADOPT_HINT}")

    def _remember(self, cloud_id: str) -> None:
        """store the id in the running config and in settings.toml"""
        self.config.backup_cloud_id = cloud_id
        if not self.settings_path.is_file():
            log.warning("no %s, cloud id %s kept in memory only", self.settings_path, cloud_id)
            return
        on_disk = Config.load(self.settings_path)
        on_disk.backup_cloud_id = cloud_id
        on_disk.save(self.settings_path)
