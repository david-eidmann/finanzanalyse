"""The outcome of checking one book entry: its new status and the changed sentences against the saved draft text
(all of them; DraftReport caps what is shown)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .draft_entry import DraftEntry
from .draft_status import DraftStatus


@dataclass(frozen=True)
class DraftCheck:
    entry: DraftEntry
    status: DraftStatus
    changes: list[str] = field(default_factory=list)
