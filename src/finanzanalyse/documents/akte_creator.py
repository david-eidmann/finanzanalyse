"""'finanz akten new <bereich>/<akte>': folder, dokumente/ (with .gitkeep so git keeps it), the
commented akte.toml template and an empty notizen.md. Never overwrites anything."""
from __future__ import annotations

from pathlib import Path

from ..contracts.akte_layout import AkteLayout
from ..contracts.akte_template import AkteTemplate
from ..contracts.akte_toml_reader import AkteTomlReader
from ..core.atomic_writer import AtomicWriter
from .akten_root import AktenRoot
from .documents_error import DocumentsError


class AkteCreator:
    NOTES_FILE = "notizen.md"

    def __init__(self, root: AktenRoot):
        self.root = root

    def create(self, akte_key: str, title: str | None = None) -> tuple[str, list[Path]]:
        """returns the checked key and the files written (existing ones are kept)"""
        try:
            key = AkteLayout.check_key(akte_key)
        except ValueError as e:
            raise DocumentsError(str(e)) from None
        title = (title or key.split("/", 1)[1].replace("_", " ").replace("-", " ")).strip()
        folder = self.root.akte_dir(key)
        docs = self.root.docs_dir(key)
        docs.mkdir(parents=True, exist_ok=True)
        written = []
        for path, text in ((folder / AkteTomlReader.FILE_NAME, AkteTemplate().text(title)),
                           (folder / self.NOTES_FILE, f"# {title}\n\nAnalyse, Entscheidungen, offene Punkte.\n"),
                           (docs / ".gitkeep", "")):
            if not path.exists():
                AtomicWriter(path).write_text(text)
                written.append(path)
        if not written:
            raise DocumentsError(f"Akte {key} gibt es schon ({folder})")
        return key, written
