"""Turns LINK verdicts into version groups to write (union-find over the archive): the existing
valid links are the starting groups; each verdict joins two groups unless Gunnar separated any file of
the one from any file of the other (refused, named). Every changed group gets its main (MainChoice,
or the one Gunnar named by hand) and is flattened: every other member points straight at the main -
a version never points to a version."""
from __future__ import annotations

from typing import Iterable

from ..archive.archived_document import ArchivedDocument
from .main_choice import MainChoice
from .pair_verdict import PairVerdict
from .planned_group import PlannedGroup


class VersionPlan:
    REPOINTED = "Hauptdokument der Gruppe gewechselt"

    def __init__(self, documents: Iterable[ArchivedDocument], fingerprints: dict[str, str] | None = None):
        self.documents = {d.sha256: d for d in documents}
        self.fingerprints = fingerprints or {}
        self._parent = {sha: sha for sha in self.documents}
        self._members = {sha: {sha} for sha in self.documents}
        self.refused: list[tuple[PairVerdict, ArchivedDocument, ArchivedDocument]] = []
        for d in self.documents.values():
            if d.main_sha in self.documents:
                self._union(d.sha256, d.main_sha)

    def groups(self, verdicts: Iterable[PairVerdict], main: str | None = None,
               allow_separated: bool = False) -> list[PlannedGroup]:
        """main: the id Gunnar named as main document (by hand; its group is the one changed);
        allow_separated: 'verknuepfen --trotzdem' overrides nicht_fassung_von"""
        reasons: dict[str, str] = {}
        touched: list[str] = []
        for v in verdicts:
            a, b = v.shas
            ra, rb = self._find(a), self._find(b)
            if ra == rb:
                continue
            separated = self._separated(ra, rb)
            if separated and not allow_separated:
                self.refused.append((v, *separated))
                continue
            for sha in (a, b):
                reasons.setdefault(sha, v.reason)
            touched.append(self._union(ra, rb))
        result = []
        for root in dict.fromkeys(self._find(r) for r in touched):
            members = [self.documents[s] for s in sorted(self._members[root])]
            result.append(self._planned(members, reasons, main))
        return [g for g in result if g.joining or g.clear_main]

    def _planned(self, members: list[ArchivedDocument], reasons: dict[str, str], forced: str | None) -> PlannedGroup:
        if forced is not None and forced in {m.sha256 for m in members}:
            main = self.documents[forced]
        else:
            mains = [m for m in members if m.version_count and not m.main_sha]
            main = MainChoice.of(members, mains[0] if len(mains) == 1 else None, self.fingerprints)
        group = PlannedGroup(main)
        for m in members:
            if m.sha256 != main.sha256 and m.version_of != main.sha256:
                group.joining.append((m, reasons.get(m.sha256, self.REPOINTED)))
        return group

    def _separated(self, ra: str, rb: str) -> tuple[ArchivedDocument, ArchivedDocument] | None:
        for x in sorted(self._members[ra]):
            for y in sorted(self._members[rb]):
                dx, dy = self.documents[x], self.documents[y]
                if y in dx.not_version_of or x in dy.not_version_of:
                    return dx, dy
        return None

    def _find(self, sha: str) -> str:
        while self._parent[sha] != sha:
            self._parent[sha] = self._parent[self._parent[sha]]
            sha = self._parent[sha]
        return sha

    def _union(self, a: str, b: str) -> str:
        ra, rb = self._find(a), self._find(b)
        if ra == rb:
            return ra
        if len(self._members[ra]) < len(self._members[rb]):
            ra, rb = rb, ra
        self._parent[rb] = ra
        self._members[ra] |= self._members.pop(rb)
        return ra
