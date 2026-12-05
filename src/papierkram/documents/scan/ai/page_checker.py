"""The cheap check of one probably empty page (CheckPrompt) -> PageCheck. The image is sent at
CheckPrompt.EDGE as rendered (rotation does not matter for 'is there anything'). slot: the call's BatchSlot on the
batch path (ReadingRun builds it). Thread-safe."""
from __future__ import annotations

from datetime import datetime

from .check_prompt import CheckPrompt
from .page_check import PageCheck
from .scan_model_client import ScanModelClient
from .usage_record import UsageRecord


class PageChecker:
    stage = "pruefen"

    def __init__(self, client: ScanModelClient, model: str, effort: str = CheckPrompt.EFFORT):
        self.client = client
        self.model = model
        self.effort = effort
        self.edge = CheckPrompt.EDGE

    def _arguments(self) -> dict:
        """the arguments of the call (ScanModelClient.call) besides the image"""
        return dict(model=self.model, system=CheckPrompt.SYSTEM, schema=CheckPrompt.schema(), effort=self.effort,
                    max_tokens=CheckPrompt.MAX_TOKENS, text=CheckPrompt.USER)

    def check(self, image_jpeg: bytes, name: str = "Seite", slot=None) -> PageCheck:
        answer = self.client.call(name, image_jpeg=image_jpeg, **self._arguments(), slot=slot)
        return PageCheck(model=answer.model, prompt_version=CheckPrompt.VERSION, art=answer.answer["art"],
                         grund=answer.answer["grund"], usage=UsageRecord.to_dict(answer.usage),
                         usd=UsageRecord.usd(answer.usage), datum=datetime.now().isoformat(timespec="seconds"))
