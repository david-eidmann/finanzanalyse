"""Links and unlinks versions in the sidecars (the truth) and keeps the index in step - nothing is
ever deleted: both originals and both sidecars stay. A link is a pointer only: fassung_von in the
version's sidecar (DocumentStore.rewrite: hand edits and comments survive, a sidecar changed since it
was read is refused). Nothing is copied into the main, nothing removed - what lists, search and
fristen show for the paper is computed when reading (ArchivedDocument.version_files, DeadlineList),
so unlinking restores the previous state exactly. The main's sidecar is written only when it must
lose a fassung_von of its own (it was a version, or its link pointed nowhere) or, with --trotzdem,
a nicht_fassung_von naming a member.

- after_intake(shas): the matcher for the documents an intake just stored, against the archive -
  only lists certain and possible pairs, never links (the end of every real intake run); a failure
  of the check is a line in the report, never the loss of the run's report;
- search(dry_run): the whole archive - back-fills missing textabdruck first (FingerprintBackfill) and
  links the certain pairs ('dubletten suchen');
- listing(): existing groups, links that point nowhere, possible pairs and certain pairs not yet
  linked - nothing written;
- link(main, version, force): by hand; the named main stays main, chains are flattened;
- point(main_sha, version_sha, reason): the same for code that knows both ids (the intake's
  text-identical shortcut);
- separate(a, b): unlink (or only record) 'not the same paper' (nicht_fassung_von)."""
from __future__ import annotations

import logging
import sqlite3
from typing import Iterable

from ..archive.archive_session import ArchiveSession
from ..archive.archived_document import ArchivedDocument
from ..documents_error import DocumentsError
from .fingerprint_backfill import FingerprintBackfill
from .pair_verdict import PairVerdict
from .planned_group import PlannedGroup
from .version_candidate import VersionCandidate
from .version_link import VersionLink
from .version_matcher import VersionMatcher
from .version_plan import VersionPlan
from .version_report import VersionReport
from .version_separation import VersionSeparation
from .versions_error import VersionsError

log = logging.getLogger("finanzanalyse.documents.versions")


class VersionLinker:
    BY_HAND = "von Hand"

    def __init__(self, session: ArchiveSession):
        self.session = session

    # --- automatic -----------------------------------------------------------------------------------
    def after_intake(self, shas: Iterable[str]) -> VersionReport:
        """list (never link) what the stored documents may be versions of"""
        report = VersionReport(dry_run=True)
        focus = set(shas)
        if not focus:
            return report
        try:
            self._list(report, self.session.repo.all(), focus, {})
        except (DocumentsError, OSError, sqlite3.Error) as e:   # documents are stored: keep the run's report
            log.warning("version check after intake failed: %s", e)
            report.failures.append(f"Prüfung auf Fassungen fehlgeschlagen ({e}) - später 'finanz dokumente "
                                   "dubletten' aufrufen")
        return report

    def search(self, dry_run: bool = False) -> VersionReport:
        report = VersionReport(dry_run=dry_run)
        fingerprints = FingerprintBackfill(self.session).run(self.session.repo.all(), dry_run, report)
        documents = self.session.repo.all()
        verdicts = self._verdicts(documents, None, fingerprints, report)
        report.possible = [v for v in verdicts if v.kind == PairVerdict.POSSIBLE]
        plan = VersionPlan(documents, fingerprints)
        groups = plan.groups(v for v in verdicts if v.kind == PairVerdict.LINK)
        report.failures += [f"{a.sha256[:8]} und {b.sha256[:8]} nicht verknüpft ({v.reason}): {a.sha256[:8]} und "
                            f"{b.sha256[:8]} sind als verschieden vermerkt (nicht_fassung_von)"
                            for v, a, b in plan.refused]
        for group in groups:
            if dry_run:
                report.links += [VersionLink(group.main, d, reason) for d, reason in group.joining]
                continue
            try:
                report.links += self._write(group)
            except DocumentsError as e:       # one group (a sidecar changed meanwhile, ...): named, run goes on
                log.warning("version group of %s not written: %s", group.main.path, e)
                report.failures.append(f"Gruppe um {group.main.sha256[:8]} nicht verknüpft: {e}")
        return report

    def listing(self) -> VersionReport:
        repo = self.session.repo
        report = VersionReport(dry_run=True)
        report.groups = [(m, list(m.version_files)) for m in repo.papers() if m.version_files]
        report.invalid = repo.invalid_versions()
        self._list(report, repo.all(), None, {})
        return report

    def _list(self, report: VersionReport, documents: list[ArchivedDocument], focus: set[str] | None,
              fingerprints: dict[str, str]) -> None:
        verdicts = self._verdicts(documents, focus, fingerprints, report)
        report.pending = [v for v in verdicts if v.kind == PairVerdict.LINK]
        report.possible = [v for v in verdicts if v.kind == PairVerdict.POSSIBLE]

    def _verdicts(self, documents: list[ArchivedDocument], focus: set[str] | None, fingerprints: dict[str, str],
                  report: VersionReport) -> list[PairVerdict]:
        candidates = [VersionCandidate.of(d, fingerprints.get(d.sha256)) for d in documents]
        matcher = VersionMatcher(candidates, self.session.repo.transcripts)
        verdicts = matcher.verdicts(focus)
        report.documents = len(documents)
        report.pairs_checked += matcher.pairs_checked
        report.texts_compared += matcher.texts_compared
        return verdicts

    # --- by hand -------------------------------------------------------------------------------------
    def link(self, main_ref: str, version_ref: str, force: bool = False) -> tuple[list[VersionLink], list[str]]:
        """(links written, notes); [] when the version already belongs to that main"""
        main, version = self.session.document(main_ref), self.session.document(version_ref)
        return self._link(main, version, self.BY_HAND, force)

    def point(self, main_sha: str, version_sha: str, reason: str) -> list[VersionLink]:
        """version_sha becomes a version of main_sha (a main that is itself a version: of its main) -
        only fassung_von is written. VersionsError (nothing written) for a separated pair, a cycle or an
        id not in the index."""
        repo = self.session.repo
        main, version = repo.find_sha(main_sha), repo.find_sha(version_sha)
        if main is None or version is None:
            raise VersionsError(f"Gunnar, {(main_sha if main is None else version_sha)[:8]} steht nicht im Archiv-"
                                "Index - nichts verknüpft")
        links, _ = self._link(main, version, reason, force=False)
        return links

    def _link(self, main: ArchivedDocument, version: ArchivedDocument, reason: str,
              force: bool) -> tuple[list[VersionLink], list[str]]:
        repo = self.session.repo
        if main.sha256 == version.sha256:
            raise VersionsError(f"Gunnar, {main.sha256[:8]} kann nicht Fassung von sich selbst sein")
        notes = []
        named = main.sha256[:8]
        if main.is_version:
            notes.append(f"{named} ist selbst Fassung von {main.main_sha[:8]} - verknüpft mit diesem "
                         "Hauptdokument (eine Fassung zeigt nie auf eine Fassung)")
            main = repo.find_sha(main.main_sha)
        if main.sha256 == version.sha256:
            raise VersionsError(f"Gunnar, {named} ist schon Fassung von {version.sha256[:8]} - umgekehrt "
                                f"verknüpft ergäbe das einen Kreis. Hauptdokument tauschen: erst 'finanz dokumente "
                                f"dubletten trennen {version.sha256[:8]} {named}', dann neu verknüpfen")
        if version.main_sha == main.sha256:
            return [], notes + [f"{version.sha256[:8]} ist schon Fassung von {main.sha256[:8]}"]
        plan = VersionPlan(repo.all())
        groups = plan.groups([PairVerdict(main, version, PairVerdict.LINK, reason)], main=main.sha256,
                             allow_separated=force)
        if plan.refused:
            _, a, b = plan.refused[0]
            raise VersionsError(f"Gunnar, {a.sha256[:8]} und {b.sha256[:8]} sind als verschieden vermerkt "
                                "(nicht_fassung_von, 'dubletten trennen') - nichts verknüpft. Wenn sie doch dasselbe "
                                "Papier sind: mit --trotzdem")
        links = []
        for group in groups:
            links += self._write(group, drop_separation=force)
        return links, notes

    def separate(self, a_ref: str, b_ref: str) -> VersionSeparation:
        a, b = self.session.document(a_ref), self.session.document(b_ref)
        if a.sha256 == b.sha256:
            raise VersionsError(f"Gunnar, {a.sha256[:8]} ist ein und dasselbe Dokument - nichts zu trennen")
        if a.version_of == b.sha256:
            version, other = a, b
        elif b.version_of == a.sha256:
            version, other = b, a
        elif a.main_sha and a.main_sha == b.main_sha:
            raise VersionsError(f"Gunnar, {a.sha256[:8]} und {b.sha256[:8]} sind beide Fassungen von "
                                f"{a.main_sha[:8]} - jede einzeln vom Hauptdokument trennen: 'finanz dokumente "
                                f"dubletten trennen {a.sha256[:8]} {a.main_sha[:8]}'")
        else:
            version, other = None, b
        written = version or a
        if version is None and (b.sha256 in a.not_version_of or a.sha256 in b.not_version_of):
            raise VersionsError(f"Gunnar, {a.sha256[:8]} und {b.sha256[:8]} sind schon als verschieden vermerkt - "
                                "nichts geändert")
        store = self.session.store
        stored = store.open(written.path)
        h = stored.header
        distinct = h.nicht_fassung_von if other.sha256 in h.nicht_fassung_von else (*h.nicht_fassung_von, other.sha256)
        header = h.replace(fassung_von="" if version is not None else h.fassung_von, nicht_fassung_von=distinct)
        self.session.index_document(store.rewrite(stored, header))
        log.info("separated %s from %s (unlinked: %s)", written.path, other.path, version is not None)
        return VersionSeparation(written, other, version is not None)

    # --- writing -------------------------------------------------------------------------------------
    def _write(self, group: PlannedGroup, drop_separation: bool = False) -> list[VersionLink]:
        """pointers only: every joining member's fassung_von names the main; the main's sidecar is
        written only to lose a fassung_von of its own (or, drop_separation, a member in nicht_fassung_von)"""
        store = self.session.store
        main = group.main
        members = {main.sha256, *(d.sha256 for d, _ in group.joining)}
        keep = (lambda ids: tuple(s for s in ids if s not in members)) if drop_separation else tuple
        main_stored = store.open(main.path)
        header = main_stored.header.replace(fassung_von="", nicht_fassung_von=keep(main_stored.header.nicht_fassung_von))
        if header != main_stored.header:
            self.session.index_document(store.rewrite(main_stored, header))
        links = []
        for d, reason in group.joining:
            stored = store.open(d.path)
            h = stored.header
            self.session.index_document(store.rewrite(
                stored, h.replace(fassung_von=main.sha256, nicht_fassung_von=keep(h.nicht_fassung_von))))
            links.append(VersionLink(main, d, reason))
            log.info("linked %s as version of %s (%s)", d.path, main.path, reason)
        return links
