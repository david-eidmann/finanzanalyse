"""Where the members of ZIP archives lie during one intake run: <data dir>/inbox/_entpackt/<run>/
(ArchiveRunFolder: per run, left-overs of crashed runs removed, gone when the run ends - also after
a preview, an error or Ctrl+C). Outside the drop zone daten/inbox/dokumente/ (whose listing would
take every file in it) and outside inbox/mail/; the bank import reads only files lying directly in
inbox/, never a folder.

Every member gets a folder of its own, named by a running number (folder()); the name of the file in
it is made by ZipMemberName - a path from inside an archive is never used as a path here. Nothing in
it is ever released by the intake (members have remove_after False): the folder goes as a whole."""
from __future__ import annotations

from pathlib import Path

from ...core.data_dir import DataDir
from .archive_run_folder import ArchiveRunFolder


class ZipStaging:
    NAME = "_entpackt"

    def __init__(self, data_dir: DataDir):
        self._folder = ArchiveRunFolder(data_dir.inbox / self.NAME, data_dir.root)
        self._count = 0

    @property
    def path(self) -> Path:
        return self._folder.path

    def folder(self) -> Path:
        """a new, empty folder of its own for one member"""
        self._count += 1
        folder = self.path / str(self._count)
        folder.mkdir()
        return folder

    def discard(self, folder: Path) -> None:
        """removes one member's folder (what an archive refused as a whole had left)"""
        if self.path not in Path(folder).parents:
            raise ValueError(f"{folder} is not a folder of this staging")
        self._folder.remove(Path(folder))

    def __enter__(self) -> "ZipStaging":
        self._folder.__enter__()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self._folder.__exit__(exc_type, exc, tb)
