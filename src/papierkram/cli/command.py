"""Base class of every CLI command (contract: docs/modules.md).

A command is registered as "package.module:ClassName" and imported only when it is called.
The registry instantiates it without arguments, lets it add its options to an argparse parser
(configure), then calls run(args, ctx) with an AppContext. run returns the exit code (0 = ok)
and raises UserError for anything Gunnar can fix - the frame prints it without a traceback."""
from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..app_context import AppContext


class Command:
    # False for commands that must work before 'papierkram init' (init, key import, restore)
    requires_init: bool = True

    def configure(self, parser: argparse.ArgumentParser) -> None:
        """add this command's arguments; default: none"""

    def run(self, args: argparse.Namespace, ctx: "AppContext") -> int:
        raise NotImplementedError(f"{type(self).__name__}.run")
