"""A fetched batch answer (a plain dict, as stored in the inbox) with attribute access like an SDK message, so
the unchanged evaluation of ClaudeTranscriber reads it: stop_reason, stop_details.category, content[*].type /
.text, model, usage.* - a missing attribute is None, a nested dict is a BatchMessage again, a list a list of
them. usage.service_tier is always 'batch' (TranscriptionUsage prices it at the batch price)."""
from __future__ import annotations

import copy


class BatchMessage:
    SERVICE_TIER = "batch"

    def __init__(self, data: dict):
        self._data = data

    @classmethod
    def of(cls, data: dict) -> "BatchMessage":
        data = copy.deepcopy(data)
        usage = data.get("usage")
        data["usage"] = dict(usage) if isinstance(usage, dict) else {}
        data["usage"]["service_tier"] = cls.SERVICE_TIER
        return cls(data)

    def __getattr__(self, name: str):
        if name.startswith("_"):
            raise AttributeError(name)
        return self._wrap(self._data.get(name))

    @classmethod
    def _wrap(cls, value):
        if isinstance(value, dict):
            return cls(value)
        if isinstance(value, list):
            return [cls._wrap(v) for v in value]
        return value

    def to_dict(self) -> dict:
        return copy.deepcopy(self._data)

    def __repr__(self) -> str:
        return f"BatchMessage({sorted(self._data)})"
