"""One file on its way into the archive: where it lies, what it was called, whether it may reach the
API, the hints and presets that come with it and what happens to it afterwards.

remove_after: the source is deleted once the stored original was re-hashed and the sidecar read
back (drop zone, mail extracts, --verschieben); otherwise it stays (explicit files, the takeover).
mail_item: a mail extract whose JSON sidecar (and empty folder) goes with it.
provenance: where the file was found ([[herkunft]]): a new document gets it in its header, a
duplicate gets it appended (unless the same place is recorded already).
explicit_move: the caller asked to delete a source outside daten/inbox/ after storing it (only
'akten add --verschieben'); SourceRelease deletes nothing outside the inbox without it."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..archive.provenance import Provenance
from ..mail_inbox_item import MailInboxItem
from ..transcription.transcription_hints import TranscriptionHints
from .intake_presets import IntakePresets


@dataclass(frozen=True)
class IntakeSource:
    DROP_ZONE, LOCAL_ZONE, FILE, MAIL, AKTE = "eingang", "eingang/lokal", "datei", "mail", "akte"

    path: Path
    origin: str
    local: bool = False
    remove_after: bool = False
    original_name: str = ""
    hints: TranscriptionHints = field(default_factory=TranscriptionHints)
    presets: IntakePresets = field(default_factory=IntakePresets)
    mail_item: MailInboxItem | None = None
    provenance: Provenance | None = None
    explicit_move: bool = False

    def __post_init__(self):
        object.__setattr__(self, "path", Path(self.path))
        if not self.original_name:
            object.__setattr__(self, "original_name", self.path.name)

    @property
    def route(self) -> str:
        """'lokal' (never sent to the API) or 'api'"""
        return "lokal" if self.local else "api"
