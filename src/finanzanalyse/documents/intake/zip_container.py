"""What became of one ZIP archive of the run (ZipExpansion): its member sources, the entries of the list
'nicht aufgenommen' for members (and nested archives) that did not become a source, or the one entry
for the archive refused as a whole (refusal: broken, password, over a limit, below a bank folder).

The archive itself is never stored. It may leave its place (drop zone, mail staging) only when
nothing of it can get lost (releasable): it was unpacked, every member source ended stored or known
in the archive (a twin counts), and no member has an entry other than Beipack - a member left out by
a pattern, by its type or content, unsupported, failed, waiting, refused or nested too deep keeps the
archive where it is (the next run finds the archived members by their hash). Only the known junk
names (ZipMemberName.silent) have no entry and do not count."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..notfiled.not_filed_entry import NotFiledEntry
from ..notfiled.not_filed_reason import NotFiledReason
from .intake_source import IntakeSource


@dataclass
class ZipContainer:
    source: IntakeSource
    members: list[IntakeSource] = field(default_factory=list)
    not_filed: list[NotFiledEntry] = field(default_factory=list)
    refusal: NotFiledEntry | None = None
    reason: str = ""                    # refused: the whole text for the report (the entry's lacks the name)
    sha256: str = ""                    # the archive's bytes when it was unpacked (release checks them)

    @property
    def entries(self) -> list[NotFiledEntry]:
        """every entry of this archive for the list 'nicht aufgenommen'"""
        return [self.refusal] if self.refusal is not None else list(self.not_filed)

    def unsettled(self, settled: Callable[[IntakeSource], bool]) -> int:
        """the files of the archive that keep it: entries other than Beipack and member sources not
        settled(member) - stored, or known in the archive already"""
        return (sum(1 for e in self.not_filed if e.reason != NotFiledReason.BOILERPLATE)
                + sum(1 for m in self.members if not settled(m)))

    def releasable(self, settled: Callable[[IntakeSource], bool]) -> bool:
        return self.refusal is None and self.unsettled(settled) == 0
