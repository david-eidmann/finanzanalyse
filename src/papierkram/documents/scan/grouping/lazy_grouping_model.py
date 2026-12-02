"""A GroupingModel that builds the real client only when the first call is actually sent: a rerun that
finds every window in the cache needs no API key and makes no connection."""
from __future__ import annotations

from typing import Callable


class LazyGroupingModel:
    def __init__(self, factory: Callable[[], object]):
        self._factory = factory
        self._client = None

    @property
    def created(self) -> bool:
        return self._client is not None

    def ask(self, **kwargs):
        if self._client is None:
            self._client = self._factory()
        return self._client.ask(**kwargs)
