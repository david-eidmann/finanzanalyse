"""Base class of a source for the Fehlliste ('papierkram akten missing').

A module contributes providers without touching this module: it lists them in
<module>/missing_providers.py as PROVIDERS = ["papierkram.<module>.<file>:<Class>"]
(MissingProviderDiscovery reads those files). A provider has a constructor without arguments and
returns MissingItems; it reads other modules only through their classes."""
from __future__ import annotations

from .missing_context import MissingContext
from .missing_item import MissingItem


class MissingProvider:
    name: str = ""   # short German label, shown with --json

    def items(self, context: MissingContext) -> list[MissingItem]:
        raise NotImplementedError(f"{type(self).__name__}.items")
