"""What 'papierkram dokumente dubletten liste' shows, read from the index alone (no ArchiveSession needed,
nothing written) - for the CLI (VersionLinker.listing delegates here) and the local web page:

- groups(): the existing version groups (main, its valid versions) - only those papers are loaded;
- invalid(): links that are no valid link (ArchiveRepository.invalid_versions);
- report(progress): both plus the matcher's pairs over the whole archive (certain but not yet linked,
  possible) - the expensive part; progress(done, total) as VersionMatcher.verdicts, an exception it
  raises aborts the run;
- pairs_into / verdicts: the matcher run on given documents (VersionLinker's intake check and search
  use them as well)."""
from __future__ import annotations

from typing import Callable

from ..archive.archive_repository import ArchiveRepository
from ..archive.archived_document import ArchivedDocument
from .pair_verdict import PairVerdict
from .version_candidate import VersionCandidate
from .version_matcher import VersionMatcher
from .version_report import VersionReport

Progress = Callable[[int, int | None], None]


class VersionListing:
    def __init__(self, repo: ArchiveRepository):
        self.repo = repo

    def groups(self) -> list[tuple[ArchivedDocument, list[ArchivedDocument]]]:
        return self.repo.version_groups()

    def invalid(self) -> list[tuple[str, str, str]]:
        """(path, fassung_von, reason)"""
        return self.repo.invalid_versions()

    def report(self, progress: Progress | None = None) -> VersionReport:
        report = VersionReport(dry_run=True)
        report.groups = self.groups()
        report.invalid = self.invalid()
        self.pairs_into(report, self.repo.all(), None, {}, progress)
        return report

    def pairs_into(self, report: VersionReport, documents: list[ArchivedDocument], focus: set[str] | None,
                   fingerprints: dict[str, str], progress: Progress | None = None) -> None:
        """certain pairs not yet linked (pending) and possible pairs of these documents into report"""
        verdicts = self.verdicts(documents, focus, fingerprints, report, progress)
        report.pending = [v for v in verdicts if v.kind == PairVerdict.LINK]
        report.possible = [v for v in verdicts if v.kind == PairVerdict.POSSIBLE]

    def verdicts(self, documents: list[ArchivedDocument], focus: set[str] | None, fingerprints: dict[str, str],
                 report: VersionReport, progress: Progress | None = None) -> list[PairVerdict]:
        """the matcher's verdicts; the counts go into report"""
        candidates = [VersionCandidate.of(d, fingerprints.get(d.sha256)) for d in documents]
        matcher = VersionMatcher(candidates, self.repo.transcripts)
        verdicts = matcher.verdicts(focus, progress)
        report.documents = len(documents)
        report.pairs_checked += matcher.pairs_checked
        report.texts_compared += matcher.texts_compared
        return verdicts
