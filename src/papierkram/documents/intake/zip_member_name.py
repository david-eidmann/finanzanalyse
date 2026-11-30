"""The name of one ZIP member, made harmless. The member's path inside the archive is NEVER used as a
path on disk: it may be '../../x.pdf', 'C:\\x.pdf', '/etc/x' or hold control characters.

- path: the member's path for texts and the provenance - '\\' and '/' both separators, control
  characters removed, empty parts and '.'/'..' dropped, joined with '/' ('../../x.pdf' -> 'x.pdf');
- name: its last part (the member's own name, '' when nothing is left);
- file_name: a name that is safe as ONE file name on Windows - characters Windows forbids replaced,
  trailing dots and spaces stripped, reserved device names (CON, NUL, COM1 ...) prefixed with '_',
  shortened to MAX_CHARS with its extension kept; '' when nothing is left;
- silent: the known junk only - a macOS resource fork ('._*' below '__MACOSX/'), '.DS_Store',
  desktop.ini, Thumbs.db: skipped without an entry and not counted for releasing the archive. Every
  other dot file and every other file below '__MACOSX/' is an ordinary member."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from ...core.ignored_file_name import IgnoredFileName


@dataclass(frozen=True)
class ZipMemberName:
    MAX_CHARS = 100
    MAX_EXTENSION = 12
    MAC_FOLDER = "__macosx"
    JUNK = frozenset({".ds_store", *IgnoredFileName.SYSTEM_NAMES})     # compared case-insensitively
    _CONTROL = re.compile(r"[\x00-\x1f\x7f]")
    _FORBIDDEN = re.compile(r'[<>:"/\\|?*]')
    _RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?", re.IGNORECASE)

    raw: str

    @property
    def parts(self) -> tuple[str, ...]:
        cleaned = (self._CONTROL.sub("", part) for part in self.raw.replace("\\", "/").split("/"))
        return tuple(part for part in cleaned if part.strip() not in ("", ".", ".."))

    @property
    def path(self) -> str:
        return "/".join(self.parts)

    @property
    def name(self) -> str:
        parts = self.parts
        return parts[-1] if parts else ""

    @property
    def silent(self) -> bool:
        if self.raw.endswith(("/", "\\")):
            return True
        parts = self.parts
        name = self.name
        if name.startswith("._") and any(part.casefold() == self.MAC_FOLDER for part in parts[:-1]):
            return True
        return name.casefold() in self.JUNK

    @property
    def file_name(self) -> str:
        name = self._FORBIDDEN.sub("_", self.name).strip().rstrip(". ")
        if not name:
            return ""
        if self._RESERVED.fullmatch(name):
            name = "_" + name
        if len(name) <= self.MAX_CHARS:
            return name
        suffix = PurePosixPath(name).suffix
        if len(suffix) > self.MAX_EXTENSION:
            suffix = ""
        stem = name[:len(name) - len(suffix)] if suffix else name
        return stem[:self.MAX_CHARS - len(suffix)].rstrip(". ") + suffix
