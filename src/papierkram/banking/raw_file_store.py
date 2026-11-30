"""The archive of imported raw files: daten/bank/<bank>/<konto>/<readable name>, byte-identical
copies, never overwritten (a name collision with other content gets a suffix _2, _3, ...)."""
from __future__ import annotations

import contextlib
from pathlib import Path

from ..core.atomic_writer import AtomicWriter
from ..core.data_dir import DataDir
from ..core.file_hash import FileHash


class RawFileStore:
    def __init__(self, data_dir: DataDir):
        self.data_dir = data_dir

    def store(self, source: Path, storage_key: str, stem: str, sha256: str) -> tuple[str, bool]:
        """(path relative to the data dir with '/', created); an identical file already there is reused"""
        folder = self.data_dir.bank / storage_key
        suffix = source.suffix.lower()
        for n in range(1, 1000):
            target = folder / f"{stem}{'' if n == 1 else f'_{n}'}{suffix}"
            if target.exists():
                if FileHash.sha256(target) == sha256:
                    return self.relative(target), False
                continue
            AtomicWriter(target).copy_from(source)
            if FileHash.sha256(target) != sha256:
                target.unlink()
                raise OSError(f"Kopie von {source} nach {target} weicht ab")
            return self.relative(target), True
        raise OSError(f"kein freier Name für {stem}{suffix} in {folder}")

    def restore_if_missing(self, source: Path, relative_path: str) -> bool:
        """put the archived copy back from an identical file; True if it was missing"""
        target = self.absolute(relative_path)
        if target.exists():
            return False
        AtomicWriter(target).copy_from(source)
        return True

    def discard(self, relative_path: str) -> None:
        with contextlib.suppress(FileNotFoundError):
            self.absolute(relative_path).unlink()

    def absolute(self, relative_path: str) -> Path:
        return self.data_dir.root / Path(*relative_path.split("/"))

    def relative(self, path: Path) -> str:
        return path.relative_to(self.data_dir.root).as_posix()
