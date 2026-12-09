"""A folder of the data dir mirrored file by file into the cloud: each content once as
<cloud>/<name>/<sha256>.age (opaque name), plus an encrypted manifest relative path -> sha256
(TreeManifest). The backup knows four trees (for_data_dir), all only as paths:

    bank            daten/bank            bank/<sha>.age            bank_manifest.json.age            immutable
    dokumente       daten/dokumente       dokumente/<sha>.age       dokumente_manifest.json.age       mutable
    karten          daten/karten          karten/<sha>.age          karten_manifest.json.age          mutable
    mail_entwuerfe  daten/mail_entwuerfe  mail_entwuerfe/<sha>.age  mail_entwuerfe_manifest.json.age  mutable

The tree name is also the restore switch (--karten, --mail-entwuerfe: backup_restore_command.py).

immutable: the files are meant never to change (raw bank exports) - a changed content is
reported as a warning. mutable: a changed file (a document's Markdown sidecar after a tag edit
or a new transcription) is simply uploaded again. Either way the earlier content stays in the
cloud and listed in the manifest entry's 'replaced'."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from ..core.ignored_file_name import IgnoredFileName
from ..core.data_dir import DataDir
from ..core.errors import BackupError
from ..core.file_hash import FileHash


@dataclass(frozen=True)
class MirroredTree:
    name: str                    # also the cloud blob folder; manifest '<name>_manifest.json.age'
    root: Path                   # the local folder
    immutable: bool
    label: str                   # German, one file: 'Bankdatei'
    label_plural: str            # 'Bankdateien'
    # temp_* (half-written atomic files) is always skipped; skip_ignored_names: also every path
    # with a part core's IgnoredFileName ignores (dot files and folders, desktop.ini, Thumbs.db) -
    # the same rule the document archive itself applies
    skip_ignored_names: bool = False
    restore_hint: str = ""        # German line after files of this tree came back

    @classmethod
    def for_data_dir(cls, data_dir: DataDir) -> tuple["MirroredTree", ...]:
        """every mirrored tree, in the order a run handles them"""
        return (
            cls("bank", data_dir.bank, immutable=True, label="Bankdatei", label_plural="Bankdateien"),
            cls("dokumente", data_dir.documents, immutable=False, label="Archivdatei",
                label_plural="Archivdateien", skip_ignored_names=True,
                restore_hint="'papierkram dokumente reindex' ist nur nötig, wenn die Datenbank älter ist "
                             "als die zurückgeholten Archivdateien."),
            cls("karten", data_dir.cards, immutable=False, label="Kartendatei",
                label_plural="Kartendateien", skip_ignored_names=True),
            cls("mail_entwuerfe", data_dir.mail_drafts, immutable=False, label="Entwurfsbuchdatei",
                label_plural="Entwurfsbuchdateien", skip_ignored_names=True),
        )

    @property
    def restore_flag(self) -> str:
        """the switch of 'backup restore' that brings this tree back: '--karten', '--mail-entwuerfe'"""
        return "--" + self.name.replace("_", "-")

    @property
    def manifest_name(self) -> str:
        return f"{self.name}_manifest.json.age"

    def skipped(self, relative: PurePosixPath) -> bool:
        if IgnoredFileName.is_temp(relative.name):
            return True
        return self.skip_ignored_names and any(IgnoredFileName.is_ignored(part) for part in relative.parts)

    def files(self) -> dict[str, tuple[str, int]]:
        """relative path ('/'-separated) -> (sha256, size) of every file below the root that is
        backed up; a missing root is an empty tree, a file that vanishes while it is read is left out"""
        found = {}
        if self.root.is_dir():
            for p in sorted(self.root.rglob("*")):
                rel = PurePosixPath(p.relative_to(self.root).as_posix())
                if p.is_file() and not self.skipped(rel):
                    try:
                        found[rel.as_posix()] = (FileHash.sha256(p), p.stat().st_size)
                    except FileNotFoundError:   # removed while the tree was read: not there any more
                        continue
        return found

    def local_path(self, relative: str) -> Path:
        """where a manifest path lives locally; refuses anything that would leave the root (the
        manifest is validated when read - this is the second line of defence)"""
        root = self.root.resolve()
        target = (root / relative).resolve()
        if target == root or not target.is_relative_to(root):
            raise BackupError(f"{self.label} {relative!r} läge außerhalb von {self.root}")
        return target
