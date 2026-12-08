"""Where the drafts book keeps its files below the data directory (never in git):

    mail_entwuerfe/buch.json                 the book (DraftBook)
    mail_entwuerfe/texte/<nr>_eingabe.txt    the text handed to Thunderbird (UTF-8, the file -compose reads)
    mail_entwuerfe/texte/<nr>_entwurf.txt    the text of the draft as Thunderbird saved it (read back from the index)
Only paths are computed here; nothing is read or created."""
from __future__ import annotations

from pathlib import Path

from ...core.data_dir import DataDir


class DraftPaths:
    DIR = "mail_entwuerfe"

    def __init__(self, data_dir: DataDir):
        self.root = data_dir.root / self.DIR
        self.book_file = self.root / "buch.json"
        self.texts = self.root / "texte"

    def input_file(self, nr: int) -> Path:
        return self.texts / f"{nr:04d}_eingabe.txt"

    def draft_file(self, nr: int) -> Path:
        return self.texts / f"{nr:04d}_entwurf.txt"
