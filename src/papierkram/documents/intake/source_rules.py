"""The rules where documents may come from: regeln/archivquellen.toml (committed; the folder is the
one the analysis module reads its rules from - RulesRoot: <repo>/regeln, or settings.toml
[analysis] regeln - like regeln/tags.toml).

    [mail]
    ohne_absender = [...]     # company domains: 'dokumente mails' never takes their attachments
    ohne_adresse = [...]      # whole addresses of shared mailboxes: their mails are never archived
    ohne_ordner = [...]       # mail folders without post (drafts, templates, outbox): FolderExclusion
    [ordner]
    bankunterlagen = [...]    # folder names: a file below one never reaches the API (whole folder)
    bankunterlagen_gemischt = [...]   # folder names: statements and other papers - judged per file
    ausschluss = [...]        # folder or file names (globs): never read by a folder intake
    [beipack]                 # optional: shop enclosures left out by file name (BoilerplateNames)
    woerter = [...]           # words anywhere in the name ('agb', 'widerrufsbelehrung')
    namen = [...]             # the whole name ('datenschutz')
    [freigabe]
    bankunterlagen_sha256 = [...]     # sha256 of bank documents Gunnar released for the API (BankRelease)

The file is required and read strictly, failing closed (it guards the bank folders): a missing or
unreadable file, an unknown or a missing table or key, or a value that is not a list of texts is an
IntakeError naming the file and the key - never "no rule". The one exception is [beipack]: a
convenience list, so a missing table or key means "no patterns" (everything goes in - the safe
direction); what stands there is checked as strictly as the rest. An empty list is a decision written into
the file: 'ohne_absender = []' and 'ausschluss = []' as they stand; 'bankunterlagen = []' only together
with 'keine_bankunterlagen = true' in [ordner] (and that flag with a non-empty list is an error too);
'bankunterlagen_gemischt = []' as it stands (no mixed folders); 'bankunterlagen_sha256 = []' as it stands
(no bank document released - the normal state). Each entry of bankunterlagen_sha256 must be 64 hex
characters (stored lower case); anything else stops the run with the entry named.

A file below a folder of both lists counts as below a whole bank folder (the stricter rule).

Names are compared NFC-normalised and casefolded with fnmatch (matches): 'BANKENSCHEISSE' is
'bankenscheiße', a pattern like '*_files' matches 'Rechnung_files'."""
from __future__ import annotations

import fnmatch
import os
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable

from ...analysis.rules_root import RulesRoot
from .boilerplate_names import BoilerplateNames
from .intake_error import IntakeError


@dataclass(frozen=True)
class SourceRules:
    FILE_NAME = "archivquellen.toml"
    TABLES = {"mail": ("ohne_absender", "ohne_adresse", "ohne_ordner"),
              "ordner": ("bankunterlagen", "bankunterlagen_gemischt", "ausschluss"),
              "beipack": ("woerter", "namen"), "freigabe": ("bankunterlagen_sha256",)}
    OPTIONAL_TABLES = ("beipack",)                 # absent: no patterns (see the module docstring)
    NO_BANK_FOLDERS = "keine_bankunterlagen"      # [ordner]: the one way to say 'bankunterlagen = []' on purpose

    excluded_senders: tuple[str, ...] = ()
    bank_folders: tuple[str, ...] = ()
    mixed_bank_folders: tuple[str, ...] = ()       # statements and other papers: judged per file (BankStatementGuard)
    excluded_folders: tuple[str, ...] = ()
    boilerplate: BoilerplateNames = BoilerplateNames()
    released_bank_files: tuple[str, ...] = ()     # sha256 Gunnar released from the bank rule (BankRelease)
    excluded_addresses: tuple[str, ...] = ()       # shared mailboxes: whole addresses ([mail] ohne_adresse)
    excluded_mail_folders: tuple[str, ...] = ()    # mail folders without post ([mail] ohne_ordner, FolderExclusion)

    # --- loading -------------------------------------------------------------------------------------
    @classmethod
    def load(cls, ctx) -> "SourceRules":
        return cls.from_file(RulesRoot.from_context(ctx).path / cls.FILE_NAME)

    @classmethod
    def from_file(cls, path: Path | str) -> "SourceRules":
        path = Path(path)
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise IntakeError(f"{path}: fehlt - ohne die Regeln der Archivquellen (Bankordner, Ausschlüsse) läuft "
                              "keine Aufnahme; die Datei aus dem Repository wiederherstellen") from None
        except OSError as e:
            raise IntakeError(f"{path}: nicht lesbar ({e.strerror or type(e).__name__}) - ohne die Regeln der "
                              "Archivquellen läuft keine Aufnahme") from None
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise IntakeError(f"{path.name}: kein gültiges TOML ({e})") from None
        return cls.from_data(data, path.name)

    @classmethod
    def from_data(cls, data: dict, where: str = FILE_NAME) -> "SourceRules":
        values: dict[str, tuple[str, ...]] = {}
        no_bank_folders = False
        for table, content in data.items():
            if table not in cls.TABLES:
                raise IntakeError(f"{where}: unbekannte Tabelle [{table}] (erlaubt: {', '.join(cls.TABLES)})")
            if not isinstance(content, dict):
                raise IntakeError(f"{where}: [{table}] muss eine Tabelle sein")
            for key, value in content.items():
                if table == "ordner" and key == cls.NO_BANK_FOLDERS:
                    if not isinstance(value, bool):
                        raise IntakeError(f"{where}: [ordner] {key}: true oder false erwartet")
                    no_bank_folders = value
                    continue
                if key not in cls.TABLES[table]:
                    raise IntakeError(f"{where}: [{table}] {key}: unbekannter Schlüssel "
                                      f"(erlaubt: {', '.join(cls.TABLES[table])})")
                if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
                    raise IntakeError(f"{where}: [{table}] {key}: Liste von Texten erwartet")
                values[key] = tuple(v.strip() for v in value)
        for table, keys in cls.TABLES.items():
            if table in cls.OPTIONAL_TABLES:
                continue
            for key in keys:
                if key not in values:
                    raise IntakeError(f"{where}: [{table}] {key} fehlt - jeder Schlüssel muss in der Datei stehen "
                                      "(eine leere Liste [] ist erlaubt)")
        if not values["bankunterlagen"] and not no_bank_folders:
            raise IntakeError(f"{where}: [ordner] bankunterlagen ist leer - damit wäre kein Bankordner geschützt; "
                              f"wenn das gewollt ist, '{cls.NO_BANK_FOLDERS} = true' dazuschreiben")
        if values["bankunterlagen"] and no_bank_folders:
            raise IntakeError(f"{where}: [ordner] {cls.NO_BANK_FOLDERS} = true, aber bankunterlagen ist nicht leer - "
                              "eines von beiden streichen")
        try:
            boilerplate = BoilerplateNames(words=values.get("woerter", ()), names=values.get("namen", ()))
        except IntakeError as e:
            raise IntakeError(f"{where}: {e}") from None
        return cls(excluded_senders=values["ohne_absender"], bank_folders=values["bankunterlagen"],
                   mixed_bank_folders=values["bankunterlagen_gemischt"], excluded_folders=values["ausschluss"],
                   boilerplate=boilerplate, released_bank_files=cls._hashes(values["bankunterlagen_sha256"], where),
                   excluded_addresses=values["ohne_adresse"], excluded_mail_folders=values["ohne_ordner"])

    @staticmethod
    def _hashes(values: tuple[str, ...], where: str) -> tuple[str, ...]:
        """[freigabe] bankunterlagen_sha256: each a sha256 (64 hex characters), lower case"""
        for value in values:
            if not re.fullmatch(r"[0-9a-fA-F]{64}", value):
                raise IntakeError(f"{where}: [freigabe] bankunterlagen_sha256: '{value}' ist keine sha256 "
                                  "(64 Hex-Zeichen erwartet)")
        return tuple(dict.fromkeys(v.lower() for v in values))

    # --- matching ------------------------------------------------------------------------------------
    @staticmethod
    def fold(text: str) -> str:
        return unicodedata.normalize("NFC", text).casefold()

    @classmethod
    def matches(cls, name: str, patterns: Iterable[str]) -> str | None:
        """the first pattern the name matches (NFC + casefold, fnmatch), else None"""
        folded = cls.fold(name)
        for pattern in patterns:
            if fnmatch.fnmatchcase(folded, cls.fold(pattern)):
                return pattern
        return None

    def is_bank_path(self, path: Path | str) -> str | None:
        """the pattern of [ordner] bankunterlagen (whole bank folder) one of whose folders the file
        lies below, else None (_folder_hit)"""
        return self._folder_hit(path, self.bank_folders)

    def is_mixed_bank_path(self, path: Path | str) -> str | None:
        """the pattern of [ordner] bankunterlagen_gemischt one of whose folders the file lies below -
        only when it is not below a whole bank folder (that rule is stricter), else None"""
        if self.is_bank_path(path) is not None:
            return None
        return self._folder_hit(path, self.mixed_bank_folders)

    def _folder_hit(self, path: Path | str, patterns: tuple[str, ...]) -> str | None:
        """checked on every folder of the absolute path as given (literally, also before a '..'),
        normalised and resolved (a junction does not hide it)"""
        if not patterns:
            return None
        literal = Path(path).absolute()
        given = Path(os.path.abspath(path))
        try:
            resolved = Path(path).resolve()
        except (OSError, ValueError, RuntimeError):
            resolved = given
        for candidate in (literal, given, resolved):
            for folder in candidate.parent.parts:
                hit = self.matches(folder.rstrip("\\/"), patterns)
                if hit is not None:
                    return hit
        return None

    def is_excluded(self, relative_posix_path: str, extra: Iterable[str] = ()) -> str | None:
        """the pattern (of [ordner] ausschluss or extra, e.g. --ohne) that matches a component of the
        relative path or the whole relative path, else None"""
        patterns = (*self.excluded_folders, *extra)
        if not patterns:
            return None
        for part in PurePosixPath(relative_posix_path).parts:
            hit = self.matches(part, patterns)
            if hit is not None:
                return hit
        return self.matches(relative_posix_path, patterns)
