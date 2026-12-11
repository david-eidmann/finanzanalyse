"""A checked request of 'mail entwurf speichern', ready to run: the number it will get, the account, the text (read
strictly as UTF-8), the attachments with their hashes and the -compose argument that points Thunderbird at the
copy of the text in the data directory."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..thunderbird_account import ThunderbirdAccount
from .compose_argument import ComposeArgument


@dataclass(frozen=True)
class DraftPlan:
    nr: int
    account: ThunderbirdAccount
    to: tuple[str, ...]
    subject: str
    text: str                                     # what is compared: the file, or the text its HTML renders to
    input_sha256: str
    input_file: Path                              # the copy Thunderbird reads (DraftPaths.input_file)
    attachments: tuple[tuple[Path, str], ...]     # (path, sha256)
    argument: ComposeArgument
    source: str = ""                              # the file content Thunderbird reads (HTML source); "" = text

    @property
    def compose_source(self) -> str:
        return self.source or self.text
