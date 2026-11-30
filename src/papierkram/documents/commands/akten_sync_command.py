"""papierkram akten sync: rebuild the Akten index from akten/, refresh the archive index, list everything
out of order and the former document folders still in akten/ (migration hint)."""
from __future__ import annotations

from ...cli.command import Command
from ..akten_index import AktenIndex


class AktenSyncCommand(Command):
    def run(self, args, ctx) -> int:
        AktenIndex(ctx).refresh(verbose=True)
        return 0
