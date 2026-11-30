"""Where a source lies, judged by file identity - never on the name or the spelling of the path
(relative, '..', other case, 8.3 names, the '\\\\?\\' prefix, a UNC path to the same folder, junctions):
- below daten/inbox/dokumente/lokal/ or below lokal/ of the quick inbox (core/quick_inbox.py), at any
  depth: it never reaches the API;
- below daten/dokumente/ (the archive): it is never taken in again, and never removed;
- below daten/inbox/ or the quick inbox: the only places a source may be deleted from after storing
  (SourceRelease);
- a folder given to the intake (FolderSources) must not be or lie inside the inbox, the quick inbox or
  the archive, and a walk never enters the data dir.

A path is below a folder when any ancestor of the path as given (absolute, not resolved: a junction
inside lokal/ that points elsewhere still counts as lokal/) or of the resolved path (a junction from
outside into lokal/) is the same directory as that folder (os.path.samestat). An ancestor that does
not exist cannot be the folder; any other error while asking counts as "below" - fail closed: a file
whose place cannot be told stays local and is not taken in.

The one place these two rules live: SourceCollector routes with it, and the intake checks it once
more right before the transcriber is chosen (Intake.transcriber_for), so no caller can bypass it."""
from __future__ import annotations

import logging
import os
from pathlib import Path

from ...core.data_dir import DataDir
from ...core.quick_inbox import QuickInbox

log = logging.getLogger("papierkram.documents.intake")


class SourceLocation:
    def __init__(self, data_dir: DataDir, quick_inbox: Path | None = None):
        """quick_inbox: Gunnar's quick inbox (AppContext.quick_inbox), None when the data dir has none"""
        self.data_dir = data_dir
        self.quick_inbox = Path(quick_inbox) if quick_inbox is not None else None

    @property
    def local_zones(self) -> tuple[Path, ...]:
        """the folders whose files never reach the API, at any depth"""
        zones = (self.data_dir.documents_inbox_local,)
        return zones + ((QuickInbox.local(self.quick_inbox),) if self.quick_inbox is not None else ())

    @property
    def inboxes(self) -> tuple[Path, ...]:
        """the folders a stored source may be deleted from: daten/inbox/ and the quick inbox"""
        return (self.data_dir.inbox,) + ((self.quick_inbox,) if self.quick_inbox is not None else ())

    def in_local_zone(self, path: Path) -> bool:
        return any(self._below(path, zone) for zone in self.local_zones)

    def in_archive(self, path: Path) -> bool:
        return self._below(path, self.data_dir.documents)

    def in_inbox(self, path: Path) -> bool:
        """below daten/inbox/ or the quick inbox - asked before a delete, so here an error means 'no': the
        source stays"""
        return any(self._below_for_delete(path, inbox) for inbox in self.inboxes)

    @classmethod
    def _below_for_delete(cls, path: Path, folder: Path) -> bool:
        try:
            inbox_stat = os.stat(folder)
            ancestors = cls._ancestors(path)
        except (OSError, ValueError):
            return False
        for ancestor in ancestors:
            try:
                if os.path.samestat(os.stat(ancestor), inbox_stat):
                    return True
            except OSError:
                continue
        return False

    def folder_within(self, folder: Path, target: Path) -> bool:
        """the folder is target itself or lies below it (identity, fail closed like _below)"""
        return self._below(Path(folder) / "_", target)

    def is_zone_child(self, path: Path) -> bool:
        """a file directly in the drop zone or directly in lokal/"""
        parents = self._parent_candidates(path)
        return any(self._same(parent, folder) for parent in parents
                   for folder in (self.data_dir.documents_inbox, self.data_dir.documents_inbox_local))

    # --- identity ------------------------------------------------------------------------------------
    @classmethod
    def _below(cls, path: Path, folder: Path) -> bool:
        try:
            folder_stat = os.stat(folder)
        except FileNotFoundError:
            return False                 # no such folder: nothing lies below it
        except OSError as e:
            log.warning("cannot stat %s (%s) - treated as below it", folder, e)
            return True
        try:
            ancestors = cls._ancestors(path)
        except (OSError, ValueError) as e:
            log.warning("cannot place %s (%s) - treated as below %s", path, e, folder)
            return True
        return any(cls._is(ancestor, folder_stat) for ancestor in ancestors)

    @staticmethod
    def _ancestors(path: Path) -> list[Path]:
        """the parents of the path as given (absolute) and of the resolved path, nearest first"""
        given = Path(os.path.abspath(path))
        resolved = Path(path).resolve()
        seen, result = set(), []
        for ancestor in [*given.parents, *resolved.parents]:
            key = os.path.normcase(str(ancestor))
            if key not in seen:
                seen.add(key)
                result.append(ancestor)
        return result

    @staticmethod
    def _parent_candidates(path: Path) -> list[Path]:
        return [Path(os.path.abspath(path)).parent, Path(path).resolve().parent]

    @staticmethod
    def _same(directory: Path, folder: Path) -> bool:
        """for is_zone_child only - an error means 'no': a zone child is moved, so it must be sure"""
        try:
            return os.path.samestat(os.stat(directory), os.stat(folder))
        except OSError:
            return False

    @staticmethod
    def _is(directory: Path, folder_stat: os.stat_result) -> bool:
        try:
            return os.path.samestat(os.stat(directory), folder_stat)
        except FileNotFoundError:
            return False                 # an ancestor that does not exist is not the folder
        except OSError as e:
            log.warning("cannot stat %s (%s) - treated as the folder", directory, e)
            return True
