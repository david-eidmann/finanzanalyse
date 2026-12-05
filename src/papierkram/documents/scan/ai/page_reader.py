"""Reads one page image with the reader model (PagePrompt) -> PageReading.

The image is a JPEG of the page rotated by sent_rotation (clockwise) before sending; the answer's drehung is
relative to that image (PageReading.rotation adds both). An answer that does not fit the schema is a paid
failure: TranscriptionError carrying the usage (raised by ScanModelClient). slot: the call's BatchSlot on the batch
path (ReadingRun builds it). Thread-safe (no state per call)."""
from __future__ import annotations

from datetime import datetime

from .page_prompt import PagePrompt
from .page_reading import PageReading
from .scan_model_client import ScanModelClient
from .usage_record import UsageRecord


class PageReader:
    DEFAULT_EFFORT = "medium"

    def __init__(self, client: ScanModelClient, model: str, edge: int, effort: str = DEFAULT_EFFORT,
                 role: str = "lesen", prompt=None):
        self.client = client
        self.model = model
        self.edge = edge
        self.effort = effort
        self.role = role
        self.prompt = prompt or PagePrompt()
        self._system = self.prompt.system_text()

    @property
    def stage(self) -> str:
        return self.role

    def _arguments(self, hint: str) -> dict:
        """the arguments of the call (ScanModelClient.call) besides the image"""
        return dict(model=self.model, system=self._system, schema=self.prompt.schema(), effort=self.effort,
                    max_tokens=self.prompt.MAX_TOKENS, text=self.prompt.user_text(hint))

    def read(self, image_jpeg: bytes, sent_rotation: int, hint: str = "", name: str = "Seite",
             slot=None) -> PageReading:
        answer = self.client.call(name, image_jpeg=image_jpeg, **self._arguments(hint), slot=slot)
        return PageReading(model=answer.model, prompt_version=self.prompt.VERSION, edge=self.edge,
                           sent_rotation=sent_rotation % 360, usage=UsageRecord.to_dict(answer.usage),
                           usd=UsageRecord.usd(answer.usage), datum=datetime.now().isoformat(timespec="seconds"),
                           answer=dict(answer.answer), role=self.role)
