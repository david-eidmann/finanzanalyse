"""finanz akten sync: rebuild the Akten index from akten/ and list everything out of order."""
from __future__ import annotations

from ...cli.command import Command
from ..akten_index import AktenIndex


class AktenSyncCommand(Command):
    def run(self, args, ctx) -> int:
        AktenIndex(ctx).refresh(verbose=True)
        return 0
