"""ZIP archives among the run's sources become their members, before anything is planned: every source
whose file is of type ARCHIVE (FileTypes) is unpacked into the run's ZipStaging (ZipUnpack) and replaced,
at its position, by its member sources in archive order; every other source stays as it is. The same
expansion serves a preview. Members are neither hashed nor compared here: the planner treats each
like any file (same bytes twice -> twin, known -> known, bank rule, limits).

Per member, in this order:
1. folders and the known junk (macOS resource forks '__MACOSX/._*', .DS_Store, desktop.ini, Thumbs.db):
   skipped, no entry;
2. a name that leaves nothing usable: entry 'nicht_lesbar'; a link or device entry: 'dateityp';
2a. below a bank folder ([ordner] bankunterlagen; every folder of the member path, judged by the bank
   rule's check_path at '<archive path>/<member path>', not for a local archive): 'bankunterlage'; the
   same below a mixed bank folder ([ordner] bankunterlagen_gemischt) for every type, a PDF included
   (ZipUnpack: the staged member no longer lies in the folder its per-file check needs);
3. the exclusion patterns ([ordner] ausschluss, --ohne) on the member's path inside the archive, as
   the folder walk checks a path relative to its folder: entry 'ordnermuster';
4. Beipack names (BoilerplateNames) - only for an archive whose source applies them (folder walk,
   mail: IntakeSource.boilerplate_applies), never for the drop zone or a file given by name:
   entry 'beipack';
5. the type table: LEFT_OUT -> entry with the type's reason, UNSUPPORTED -> 'dateityp', ARCHIVE -> one
   level deeper (ZipLimits.MAX_DEPTH), a document type -> an IntakeSource.
A member source inherits from its archive's source origin, local (an archive below lokal/ or with
--lokal stays local member by member), hints and presets; it has no mail_item and remove_after False,
so nothing outside the staging is ever deleted because of a member (the staging goes as a whole).

An archive for the API below a bank folder ([ordner] bankunterlagen) or a mixed one ([ordner]
bankunterlagen_gemischt: a ZIP is no checkable text PDF) is refused as a whole with the bank rule's own
text (path_check), before it is opened: its members would lie in the staging, where the folder rule no
longer sees them.

An archive Gunnar excluded ('dokumente ausschliessen', by its place or its content) is refused as a
whole without being unpacked ('ausgeschlossen', ausgelassen); an excluded member is not written
(ZipUnpack)."""
from __future__ import annotations

import logging

from ...core.file_hash import FileHash
from ..filetypes.file_category import FileCategory
from ..filetypes.file_types import FileTypes
from ..notfiled.excluded_sources import ExcludedSources
from ..notfiled.exclusion_entry import ExclusionEntry
from ..notfiled.not_filed_reason import NotFiledReason
from .bank_statement_error import BankStatementError
from .boilerplate_names import BoilerplateNames
from .intake_source import IntakeSource
from .source_rules import SourceRules
from .zip_container import ZipContainer
from .zip_expansion_result import ZipExpansionResult
from .zip_staging import ZipStaging
from .zip_unpack import ZipUnpack

log = logging.getLogger("papierkram.documents.intake")


class ZipExpansion:
    def __init__(self, staging: ZipStaging, rules: SourceRules, excluded: tuple[str, ...] = (),
                 path_check=None, excluded_sources: ExcludedSources | None = None):
        """excluded: the run's --ohne patterns; path_check: the bank rule's folder check (BankStatementGuard
        or BankRule: check_path raises BankStatementError) - None only in tests that need no bank folder;
        excluded_sources: what Gunnar excluded (Intake.excluded_sources) - an excluded archive is not
        unpacked (by its place before it is hashed, by its content after), an excluded member not written"""
        self.staging = staging
        self.rules = rules
        self.excluded = tuple(excluded)
        self.path_check = path_check
        self.excluded_sources = excluded_sources or ExcludedSources()

    @staticmethod
    def is_archive(source: IntakeSource) -> bool:
        return FileTypes.of(source.path.name).category == FileCategory.ARCHIVE

    def expand(self, sources: list[IntakeSource], boilerplate: BoilerplateNames | None = None) -> ZipExpansionResult:
        """boilerplate: the run's Beipack names (None: --mit-beipack, or a command without them); they apply
        to the members of an archive whose source has boilerplate_applies (folder walk, mail)"""
        result = ZipExpansionResult()
        for source in sources:
            if not self.is_archive(source) or not source.path.is_file():
                result.sources.append(source)       # a missing archive: the planner names it
                continue
            container = self._container(source, boilerplate if source.boilerplate_applies else None)
            result.containers.append(container)
            result.sources += container.members
            log.info("zip %s: %d member source(s), %d entr(y/ies)%s", source.path.name, len(container.members),
                     len(container.not_filed), " - refused" if container.refusal else "")
        return result

    def _container(self, source: IntakeSource, boilerplate: BoilerplateNames | None) -> ZipContainer:
        excluded = self.excluded_sources.by_key(source.not_filed(NotFiledReason.EXCLUDED, "").source_key)
        if excluded is not None:
            return self._excluded(source, excluded)
        if not source.local and self.path_check is not None:
            try:
                self.path_check.check_path(source.path)
            except BankStatementError as e:
                return ZipContainer(source, refusal=source.not_filed(NotFiledReason.BANK,
                                                                     ZipUnpack.bare(str(e), source.path.name)),
                                    reason=str(e))
        try:
            sha256 = FileHash.sha256(source.path)
        except OSError as e:
            text = f"{source.path.name}: ZIP-Archiv nicht lesbar ({e.strerror or type(e).__name__})"
            return ZipContainer(source, refusal=source.not_filed(NotFiledReason.UNREADABLE,
                                                                 ZipUnpack.bare(text, source.path.name)), reason=text)
        excluded = self.excluded_sources.by_sha(sha256)
        if excluded is not None:
            return self._excluded(source, excluded)
        path_check = None if source.local else self.path_check
        container = ZipUnpack(self.staging, self.rules, self.excluded, boilerplate, path_check,
                              self.excluded_sources).run(source)
        container.sha256 = sha256
        return container

    @staticmethod
    def _excluded(source: IntakeSource, entry: ExclusionEntry) -> ZipContainer:
        """an archive Gunnar excluded: refused as a whole, nothing of it unpacked (ausgelassen, not a failure)"""
        text = entry.text()
        return ZipContainer(source, refusal=source.not_filed(NotFiledReason.EXCLUDED, text),
                            reason=f"{source.original_name}: {text}")
