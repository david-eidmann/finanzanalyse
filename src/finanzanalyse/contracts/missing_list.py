"""The Fehlliste: items of all providers, de-duplicated and ordered by usefulness."""
from __future__ import annotations

import dataclasses

from .missing_context import MissingContext
from .missing_item import MissingItem
from .missing_provider import MissingProvider


class MissingList:
    def __init__(self, providers: list[MissingProvider]):
        self.providers = providers

    def collect(self, context: MissingContext) -> list[MissingItem]:
        seen, result = set(), []
        for provider in self.providers:
            for item in provider.items(context):
                key = (item.akte_key, item.what)
                if key in seen:
                    continue
                seen.add(key)
                result.append(dataclasses.replace(item, source=provider.name or type(provider).__name__))
        return sorted(result, key=MissingItem.sort_key)
