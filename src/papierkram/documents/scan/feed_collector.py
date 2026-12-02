"""Which scanner feeds a 'scan lauf' takes (ScanFeedRecognition decides what a feed is):
- no paths: the inboxes 'papierkram eingang' reads - the files directly in the quick inbox (ctx.quick_inbox)
  and every file below its lokal/ (any depth, local), the files directly in daten/inbox/ and in
  daten/inbox/dokumente/ and below its lokal/ (local); they leave the inbox after the verified ingest
  (FeedRelease);
- explicit paths: files, or folders (their files, not recursive, plus their sub-folder lokal/ at any depth as
  local). Explicit paths are copied, the source stays - also a file that lies in the quick inbox. A path
  inside the archive (daten/dokumente/) is refused.

Every feed is checked for the API before anything is copied; it is BLOCKED (never sent; it is only kept and
filed locally) when (first reason wins, all kept in the text):
- it lies in a local zone (lokal/ of the quick inbox or of daten/inbox/dokumente/, or lokal/ of a given folder),
- --lokal was given,
- its file name hits Gunnar's private name list (PrivateNames),
- the bank rule refuses it exactly as the intake does for a scan without a text layer (BankRule: bank folder,
  banking's PDF recognition, the statement name suspicion, a mixed bank folder; and the bytes rule
  check_copy) - fail closed: an error while checking blocks it too.
Feeds with the same bytes are taken once; the others are duplicates of the first (named; removed from the
inbox like the first). Files that are no feeds: a file given by name is named with the reason; in folders
and the inbox they are left for 'papierkram eingang' (counted only)."""
from __future__ import annotations

import logging
from pathlib import Path

from ...core.file_hash import FileHash
from ...core.quick_inbox import QuickInbox
from ..archive.document_store import DocumentStore
from ..intake.source_location import SourceLocation
from ..private_names import PrivateNames
from .feed_source import FeedSource
from .scan_error import ScanError
from .scan_feed_recognition import ScanFeedRecognition

log = logging.getLogger("papierkram.documents.scan")


class FeedCollector:
    def __init__(self, ctx, recognition: ScanFeedRecognition, local: bool = False, bank_rule=None,
                 private_names: PrivateNames | None = None):
        """bank_rule: a BankRule (None: built from the context on first use)"""
        self.ctx = ctx
        self.recognition = recognition
        self.local = local
        self.quick_inbox = ctx.quick_inbox
        self.location = SourceLocation(ctx.data_dir, self.quick_inbox)
        self.private_names = private_names if private_names is not None else PrivateNames.from_config(ctx.config)
        self._bank_rule = bank_rule
        self.not_feeds: list[tuple[str, str]] = []      # (shown, why) of files given by name
        self.other_files = 0                            # files in folders / the inbox that are no feeds
        self.notes: list[str] = []

    # --- where from ----------------------------------------------------------------------------------
    def collect(self, paths: list[str] | None = None) -> list[FeedSource]:
        """the feeds of the paths (none: the quick inbox), duplicates marked (duplicate_of)"""
        found: list[tuple[Path, bool, bool]] = []         # (path, in a local folder, remove after)
        if paths:
            for text in paths:
                path = Path(text)
                if not path.exists():
                    raise ScanError(f"{text}: gibt es nicht")
                if self.location.in_archive(path) or self._inside_data_dir(path):
                    raise ScanError(f"{text}: liegt im Datenverzeichnis - Scan-Stapel aus dem Eingang oder einem "
                                    "Ordner außerhalb nehmen")
            for text in paths:
                path = Path(text)
                if path.is_dir():
                    found += [(f, False, False) for f in self._files(path)]
                    found += [(f, True, False) for f in self._tree(path / QuickInbox.LOCAL_NAME)]
                else:
                    why = self.recognition.why_not(path)
                    if why is not None:
                        self.not_feeds.append((str(path), why))
                        continue
                    found.append((path, False, False))
        else:
            if self.quick_inbox is not None:
                found += [(f, False, True) for f in self._files(self.quick_inbox)]
                found += [(f, True, True) for f in self._tree(QuickInbox.local(self.quick_inbox))]
            data_dir = self.ctx.data_dir    # the inboxes 'papierkram eingang' reads, too
            found += [(f, False, True) for f in self._files(data_dir.inbox)]
            found += [(f, False, True) for f in self._files(data_dir.documents_inbox)]
            found += [(f, True, True) for f in self._tree(data_dir.documents_inbox_local)]
        return self._sources(found)

    def _files(self, folder: Path) -> list[Path]:
        """the feeds directly in folder (no links, no ignored names); others are counted"""
        if not folder.is_dir():
            return []
        result = []
        for entry in sorted(folder.iterdir()):
            if DocumentStore.is_ignored(entry.name) or self._is_link(entry) or not entry.is_file():
                continue
            if self.recognition.is_feed(entry):
                result.append(entry)
            else:
                self.other_files += 1
        return result

    def _tree(self, folder: Path) -> list[Path]:
        if not folder.is_dir() or self._is_link(folder):
            return []
        result = self._files(folder)
        for entry in sorted(folder.iterdir()):
            if entry.is_dir() and not self._is_link(entry) and not DocumentStore.is_ignored(entry.name):
                result += self._tree(entry)
        return result

    def _sources(self, found: list[tuple[Path, bool, bool]]) -> list[FeedSource]:
        first: dict[str, FeedSource] = {}
        result = []
        for path, local_folder, remove in found:
            sha = FileHash.sha256(path)
            blocked = self.blocked_reason(path, sha, local_folder)
            shown = self.shown(path)
            earlier = first.get(sha)
            source = FeedSource(path, sha, shown, remove_after=remove, blocked=blocked,
                                duplicate_of=earlier.shown if earlier else "")
            if earlier is None:
                first[sha] = source
            elif blocked and not earlier.blocked:         # the same bytes blocked elsewhere: blocked everywhere
                first[sha] = FeedSource(earlier.path, sha, earlier.shown, earlier.remove_after, blocked)
                result[result.index(earlier)] = first[sha]
            result.append(source)
        return result

    # --- the API gates -------------------------------------------------------------------------------
    def blocked_reason(self, path: Path, sha: str, local_folder: bool = False) -> str:
        reasons = []
        if local_folder or self.location.in_local_zone(path):
            reasons.append("liegt in lokal/ - nie an die API")
        if self.local:
            reasons.append("--lokal")
        hit = self.private_names.file_name_hit(path.name)
        if hit is not None:
            reasons.append(f"Name auf der privaten Liste ('{hit.written}')")
        bank = self._bank_refusal(path, sha)
        if bank:
            reasons.append(bank)
        return "; ".join(reasons)

    def _bank_refusal(self, path: Path, sha: str) -> str:
        from ..intake.bank_statement_error import BankStatementError
        try:
            rule = self.bank_rule
            rule.check(path, None, path.name)
            rule.check_copy(sha, path.name, path)
        except BankStatementError as e:
            return str(e)
        except Exception as e:      # noqa: BLE001 - fail closed: what cannot be checked is not sent
            log.warning("%s: bank rule check failed", path.name, exc_info=e)
            return f"lässt sich nicht als Bankunterlage ausschließen ({type(e).__name__}: {e})"
        return ""

    @property
    def bank_rule(self):
        if self._bank_rule is None:
            from ...banking.repository import BankingRepository
            from ..intake.bank_copies import BankCopies
            from ..intake.bank_rule import BankRule
            from ..intake.bank_statement_guard import BankStatementGuard
            from ..intake.source_rules import SourceRules
            self._bank_rule = BankRule(BankStatementGuard(SourceRules.load(self.ctx)),
                                       BankCopies(BankingRepository(self.ctx.database)))
        return self._bank_rule

    # --- helpers -------------------------------------------------------------------------------------
    def shown(self, path: Path) -> str:
        if self.quick_inbox is not None:
            try:
                return f"{self.quick_inbox.name}/{path.resolve().relative_to(self.quick_inbox).as_posix()}"
            except ValueError:
                pass
        return f"{path.parent.name}/{path.name}"

    def _inside_data_dir(self, path: Path) -> bool:
        return self.location.folder_within(path if path.is_dir() else path.parent, self.ctx.data_dir.root)

    @staticmethod
    def _is_link(path: Path) -> bool:
        try:
            return path.is_symlink() or path.is_junction()
        except OSError:
            return True
