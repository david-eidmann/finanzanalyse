"""A GroupingModel that builds the real client only when the first call is actually sent: a rerun that
finds every window in the cache needs no API key and makes no connection.

batched: the built client takes part in the batch path (GroupingCall asks it only while the run has a batch gate -
every such call is answered, queued or sent, so building the client then costs nothing new); False for a client
without it (a test fake: no batch path, every call as before)."""
from __future__ import annotations

from typing import Callable


class LazyGroupingModel:
    def __init__(self, factory: Callable[[], object]):
        self._factory = factory
        self._client = None

    @property
    def created(self) -> bool:
        return self._client is not None

    def _built(self):
        if self._client is None:
            self._client = self._factory()
        return self._client

    @property
    def batched(self) -> bool:
        return bool(getattr(self._built(), "batched", False))

    def ask(self, **kwargs):
        return self._built().ask(**kwargs)
