"""Unpacks ONE ZIP archive of the run (with the archives inside it, ZipLimits.MAX_DEPTH levels) into
the run's ZipStaging and judges every member - see ZipExpansion for the rules. The result is a
ZipContainer.

Safe by construction:
- opened with zipfile only; a broken archive, a member that cannot be decompressed (bad CRC, an
  unknown method) -> the archive 'nicht_lesbar'; any member with the encryption flag -> the archive
  'passwort'; both checked per archive file before or while reading, nothing of it is taken;
- a member's path is never a path here: each member is written to <staging>/<n>/<ZipMemberName.file_name>,
  a regular file written by this code (no link, no special file is ever created);
- bytes are streamed in chunks and counted; ZipLimits are checked on the bytes produced, never on a
  declared size; over a limit (also in a nested archive) -> the archive as dropped or attached is
  refused as a whole ('zu_gross') and what was written of it is removed again;
- a nested archive that is broken or has a password gets its own entry, the rest of the outer one
  goes on; one deeper than MAX_DEPTH gets an entry 'dateityp' ('zu tief verschachtelt');
- MAX_MEMBERS counts the entries of the whole tree of one outer archive (nested ones included), the
  count an archive declares in its end record is checked before its directory is read;
- the bank folder rule (path_check: the intake's BankRule.check_path, None for a local archive) judges
  every member at '<archive path>/<member path>' - every folder inside the archive (and of the outer
  member path of a nested one) counts as it would in a folder walk; a member below a bank folder
  becomes an entry 'bankunterlage', never a source. A member below a mixed bank folder ([ordner]
  bankunterlagen_gemischt) inside the archive is refused the same way whatever its type: its
  per-file check needs the folder, which the staged file no longer lies in (fail closed).

Provenance of a member (no new kind, no migration): the archive's provenance with '!/<member path>'
appended to `pfad` (datei, eingang) or `anhang` (mail); a nested member appends once more. Its key on
the list (NotFiledKey) comes from that provenance, for 'eingang' from '<archive path>!/<member path>'
(IntakeSource.container_path + member_path = list_path) - the same in every run, distinct for every member path;
members whose paths are equal or differ only in case are counted per archive and the n-th gets '#<n>'
(same_name_index, for every kind)."""
from __future__ import annotations

import dataclasses
import stat
import zipfile
import zlib
from collections import Counter
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ..archive.provenance import Provenance
from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..notfiled.excluded_sources import ExcludedSources
from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_key import NotFiledKey
from ..notfiled.not_filed_reason import NotFiledReason
from .bank_statement_error import BankStatementError
from .bank_statement_guard import BankStatementGuard
from .boilerplate_names import BoilerplateNames
from .intake_source import IntakeSource
from .source_rules import SourceRules
from .zip_container import ZipContainer
from .zip_limits import ZipLimits
from .zip_member_name import ZipMemberName
from .zip_refused_error import ZipRefusedError
from .zip_staging import ZipStaging


class ZipUnpack:
    SEPARATOR = IntakeSource.IN_ARCHIVE
    UNIX = 3                                    # ZipInfo.create_system of an archive made on Unix/macOS
    STREAM_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError, ValueError)
    END_RECORD_SPAN = 22 + 0xFFFF               # end-of-central-directory record plus the longest comment

    def __init__(self, staging: ZipStaging, rules: SourceRules, excluded: tuple[str, ...] = (),
                 boilerplate: BoilerplateNames | None = None, path_check=None,
                 excluded_sources: ExcludedSources | None = None):
        """boilerplate: the Beipack names for this archive's source (folder walk, mail), None: not applied
        (drop zone, a file given by name, --mit-beipack); path_check: the bank folder rule (check_path
        raises BankStatementError), None for a local archive; excluded_sources: the members Gunnar
        excluded by their place ('dokumente ausschliessen') - entry 'ausgeschlossen', never written"""
        self.staging = staging
        self.rules = rules
        self.excluded = tuple(excluded)
        self.boilerplate = boilerplate
        self.path_check = path_check
        self.excluded_sources = excluded_sources or ExcludedSources()
        self._folders: list[Path] = []
        self._total = 0
        self._entries = 0
        self._source: IntakeSource | None = None

    def run(self, source: IntakeSource) -> ZipContainer:
        """source: an archive of the run (a file on disk with its provenance)"""
        self._source = source
        self._folders, self._total, self._entries = [], 0, 0
        container = ZipContainer(source)
        provenance = source.provenance or NotFiledEntry.place(source.path)
        try:
            self._archive(source.path, source.original_name, provenance, "", 1, container)
        except ZipRefusedError as e:
            for folder in self._folders:
                self.staging.discard(folder)
            return ZipContainer(source, refusal=source.not_filed(e.reason, self.bare(str(e), source.original_name)),
                                reason=str(e))
        return container

    # --- one archive file ----------------------------------------------------------------------------
    def _archive(self, path: Path, shown: str, provenance: Provenance, chain: str, depth: int,
                 container: ZipContainer) -> None:
        """shown: the archive's display name ('a.zip', nested 'a.zip!/b.zip'); chain: its path inside the
        outermost archive followed by the separator ('' for the outermost one, 'b.zip!/')"""
        self._count(self._declared_entries(path), shown)
        try:
            archive = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError, *self.STREAM_ERRORS) as e:
            raise ZipRefusedError(NotFiledReason.UNREADABLE, f"{shown}: ZIP-Archiv nicht lesbar ({self._why(e)})") from None
        with archive:
            members = archive.infolist()
            self._count(len(members), shown)
            self._entries += len(members)
            if any(info.flag_bits & 0x1 for info in members):
                raise ZipRefusedError(NotFiledReason.PASSWORD, f"{shown}: ZIP-Archiv ist passwortgeschützt - nichts "
                                      "daraus aufgenommen; entpacken und die Dateien einzeln einwerfen")
            seen: Counter[str] = Counter()
            for info in members:
                self._member(archive, info, shown, provenance, chain, depth, container, seen)

    def _member(self, archive: zipfile.ZipFile, info: zipfile.ZipInfo, shown: str, provenance: Provenance,
                chain: str, depth: int, container: ZipContainer, seen: Counter[str]) -> None:
        name = ZipMemberName(info.filename)
        if name.silent or self._is_folder(info):
            return
        tree_path = f"{chain}{name.path}".replace(self.SEPARATOR, "/")     # folders of all levels
        seen[name.path.casefold()] += 1
        index = seen[name.path.casefold()]
        here = self._provenance(provenance, name.path, index)
        member_path = f"{chain}{name.path}"
        at = Path(f"{self._source.path}{self.SEPARATOR}{member_path}")

        def entry(reason: NotFiledReason, text: str) -> None:
            shown_name = name.name or info.filename
            container.not_filed.append(NotFiledEntry.of(here, reason, self.bare(text, shown_name), name=shown_name,
                                                        size_bytes=info.file_size, same_name_index=index, path=at))

        excluded = self.excluded_sources.by_key(NotFiledKey.of(here, index, at))
        if excluded is not None:            # Gunnar excluded this member: never written, never read
            return entry(NotFiledReason.EXCLUDED, excluded.text())
        if not name.file_name:
            return entry(NotFiledReason.UNREADABLE, f"{shown}: Eintrag {info.filename!r} hat keinen brauchbaren "
                                                    "Namen - nicht entpackt")
        if self._is_special(info):
            return entry(NotFiledReason.FILE_TYPE, f"{name.name}: Verknüpfung oder Sonderdatei im ZIP-Archiv "
                                                   f"{shown} - nicht entpackt")
        refused = self._bank_folder(tree_path)
        if refused is not None:
            return entry(NotFiledReason.BANK, refused)
        pattern = self.rules.is_excluded(tree_path, self.excluded)
        if pattern is not None:
            return entry(NotFiledReason.FOLDER_PATTERN, f"ausgelassen ({pattern})")
        if self.boilerplate is not None and self.boilerplate.match(name.name) is not None:
            return entry(NotFiledReason.BOILERPLATE, f"{BoilerplateNames.LABEL} - mitnehmen mit {BoilerplateNames.FLAG}")
        file_type = FileTypes.of(name.name)
        if file_type.category in (FileCategory.LEFT_OUT, FileCategory.UNSUPPORTED):
            return entry(NotFiledReason.of_code(file_type.reason), file_type.refusal(name.name))
        inner = f"{shown}{self.SEPARATOR}{name.path}"
        if file_type.category == FileCategory.ARCHIVE:
            if depth >= ZipLimits.MAX_DEPTH:
                return entry(NotFiledReason.FILE_TYPE, f"{inner}: ZIP-Archiv zu tief verschachtelt (mehr als "
                                                       f"{ZipLimits.MAX_DEPTH} Ebenen) - nicht entpackt; das Archiv "
                                                       "selbst entpacken und neu einwerfen")
            staged = self._extract(archive, info, name, shown)
            try:
                self._archive(staged, inner, here, f"{member_path}{self.SEPARATOR}", depth + 1, container)
            except ZipRefusedError as e:
                if e.reason == NotFiledReason.TOO_LARGE:    # a limit holds for the archive as a whole
                    raise
                entry(e.reason, self.bare(str(e), inner))
            return
        source = self._source
        container.members.append(IntakeSource(
            self._extract(archive, info, name, shown), source.origin, local=source.local, remove_after=False,
            original_name=name.name, hints=source.hints, presets=source.presets, mail_item=None, provenance=here,
            explicit_move=False, same_name_index=index, container=shown,
            container_path=source.path, member_path=member_path, boilerplate_applies=source.boilerplate_applies))

    # --- checks ---------------------------------------------------------------------------------------
    def _bank_folder(self, tree_path: str) -> str | None:
        """the bank rule's text when the member lies below a bank folder, judged at
        '<archive path>/<member path>' by the same check as a file on disk; None otherwise"""
        if self.path_check is None:
            return None
        at = Path(f"{self._source.path}/{tree_path}")
        try:
            self.path_check.check_path(at)
        except BankStatementError as e:
            return str(e)
        folder = self.rules.is_mixed_bank_path(at)
        if folder is not None:      # a PDF too: staged, it no longer lies in the folder its per-file check needs
            return (f"{at.name}: liegt im ZIP-Archiv unter dem gemischten Bankordner '{folder}' ([ordner] "
                    f"bankunterlagen_gemischt) und lässt sich entpackt nicht als Kontoauszug ausschließen - "
                    f"{BankStatementGuard.ONLY_LOCAL}")
        return None

    def _count(self, entries: int, shown: str) -> None:
        """MAX_MEMBERS over the whole tree of the outer archive"""
        if self._entries + entries > ZipLimits.MAX_MEMBERS:
            top = self._source.original_name
            raise ZipRefusedError(NotFiledReason.TOO_LARGE, f"{top}: ZIP-Archiv mit mehr als {ZipLimits.MAX_MEMBERS} "
                                  f"Einträgen (mit den Archiven darin; {shown}: {entries}) - nicht entpackt")

    @staticmethod
    def _declared_entries(path: Path) -> int:
        """the entry count the end-of-central-directory record declares (0 when there is none or it says
        'see ZIP64' - zipfile and the count of infolist() decide then)"""
        try:
            with open(path, "rb") as f:
                f.seek(0, 2)
                size = f.tell()
                f.seek(max(0, size - ZipUnpack.END_RECORD_SPAN))
                tail = f.read()
        except OSError:
            return 0
        at = tail.rfind(b"PK\x05\x06")
        if at < 0 or at + 12 > len(tail):
            return 0
        count = int.from_bytes(tail[at + 10:at + 12], "little")
        return 0 if count == 0xFFFF else count

    # --- writing one member --------------------------------------------------------------------------
    def _extract(self, archive: zipfile.ZipFile, info: zipfile.ZipInfo, name: ZipMemberName, shown: str) -> Path:
        """the member as a regular file of its own folder in the staging; limits on the bytes produced"""
        folder = self.staging.folder()
        self._folders.append(folder)
        target = folder / name.file_name
        produced = 0
        try:
            with archive.open(info) as stream, AtomicWriter(target).temp_file() as temp, open(temp, "xb") as out:
                while chunk := stream.read(ZipLimits.CHUNK):
                    produced += len(chunk)
                    self._total += len(chunk)
                    self._check(produced, info, name, shown)
                    out.write(chunk)
        except self.STREAM_ERRORS as e:
            raise ZipRefusedError(NotFiledReason.UNREADABLE, f"{shown}: Eintrag {name.path} nicht lesbar "
                                  f"({self._why(e)}) - ZIP-Archiv nicht entpackt") from None
        return target

    def _check(self, produced: int, info: zipfile.ZipInfo, name: ZipMemberName, shown: str) -> None:
        top = self._source.original_name
        if produced > ZipLimits.MAX_MEMBER_BYTES:
            raise ZipRefusedError(NotFiledReason.TOO_LARGE, f"{shown}: Eintrag {name.path} ist größer als "
                                  f"{self._amount(ZipLimits.MAX_MEMBER_BYTES)} - ZIP-Archiv nicht entpackt")
        if self._total > ZipLimits.MAX_TOTAL_BYTES:
            raise ZipRefusedError(NotFiledReason.TOO_LARGE, f"{top}: ZIP-Archiv ergibt entpackt mehr als "
                                  f"{self._amount(ZipLimits.MAX_TOTAL_BYTES)} - nicht entpackt")
        if produced > ZipLimits.RATIO_FLOOR and produced > ZipLimits.RATIO * max(info.compress_size, 1):
            raise ZipRefusedError(NotFiledReason.TOO_LARGE, f"{shown}: Eintrag {name.path} ist mehr als "
                                  f"{ZipLimits.RATIO}-fach gepackt (ZIP-Bombe?) - ZIP-Archiv nicht entpackt")

    # --- helpers -------------------------------------------------------------------------------------
    def _provenance(self, archive: Provenance, member_path: str, index: int) -> Provenance:
        """the member's place: '!/<member path>' after the archive's pfad (datei, eingang) or anhang (mail);
        the second archive of the same name in one mail: '#<n>' after its name"""
        if archive.art == Provenance.MAIL:
            prefix = archive.anhang
            if archive is self._source.provenance and self._source.same_name_index > 1:
                prefix += f"#{self._source.same_name_index}"
            return dataclasses.replace(archive, anhang=f"{prefix}{self.SEPARATOR}{member_path}")
        return dataclasses.replace(archive, pfad=f"{archive.pfad}{self.SEPARATOR}{member_path}")

    @staticmethod
    def _is_folder(info: zipfile.ZipInfo) -> bool:
        mode = info.external_attr >> 16
        return info.is_dir() or (info.create_system == ZipUnpack.UNIX and stat.S_ISDIR(mode))

    @staticmethod
    def _is_special(info: zipfile.ZipInfo) -> bool:
        """a link or device entry of a Unix archive (its bytes are a target path, not a file)"""
        mode = info.external_attr >> 16
        return info.create_system == ZipUnpack.UNIX and bool(stat.S_IFMT(mode)) and not stat.S_ISREG(mode)

    @staticmethod
    def bare(text: str, name: str) -> str:
        """a text for the list without the leading '<name>: ' (the list shows the name in its own column)"""
        prefix = f"{name}: "
        return text[len(prefix):] if text.startswith(prefix) else text

    @staticmethod
    def _amount(count: int) -> str:
        return f"{count // ZipLimits.MB} MB" if count >= ZipLimits.MB else f"{count} Bytes"

    @staticmethod
    def _why(error: Exception) -> str:
        return str(error) or type(error).__name__
