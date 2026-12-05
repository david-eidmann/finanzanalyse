"""A TranscriptionUsage as the plain dict stored in page records and the ledger, and back. The key 'batch'
(true) is there only for a call answered through the Message Batches API (priced at the batch price); older
records without it stay valid."""
from __future__ import annotations

from decimal import Decimal

from ...transcription.transcription_usage import TranscriptionUsage


class UsageRecord:
    KEYS = ("model", "input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens",
            "cache_write_long_tokens", "calls")

    BATCH = "batch"

    @classmethod
    def to_dict(cls, usage: TranscriptionUsage) -> dict:
        data = {k: getattr(usage, k) for k in cls.KEYS}
        if usage.batch:
            data[cls.BATCH] = True
        return data

    @classmethod
    def usd(cls, usage: TranscriptionUsage) -> str:
        """the estimated cost as text with 6 decimals; empty when the model has no known price"""
        cost = usage.cost()
        return "" if cost is None else str(cost.quantize(Decimal("0.000001")))

    @classmethod
    def to_usage(cls, data: dict) -> TranscriptionUsage:
        return TranscriptionUsage(**{k: data[k] for k in cls.KEYS if k in data}, batch=bool(data.get(cls.BATCH)))

    @classmethod
    def is_batch(cls, data: dict | None) -> bool:
        """the stored usage is of a call through the Message Batches API"""
        return bool((data or {}).get(cls.BATCH))
