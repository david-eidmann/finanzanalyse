"""The tie-break call of one page (TieBreakPrompt) -> PageTieBreak. Gets the page bands (JPEGs, upright) and
the disputed places (NumberDisputes of the reading and the verification reading); an answer for a place that
was not asked is dropped, a place without an answer stays undecided. A schema mismatch is a paid failure
(TranscriptionError with usage, raised by ScanModelClient). slot: the call's BatchSlot on the batch path (ReadingRun
builds it). Thread-safe (no state per call)."""
from __future__ import annotations

from datetime import datetime

from .number_dispute import NumberDispute
from .page_tie_break import PageTieBreak
from .scan_model_client import ScanModelClient
from .tie_break_prompt import TieBreakPrompt
from .usage_record import UsageRecord


class TieBreaker:
    stage = "drittlesen"

    def __init__(self, client: ScanModelClient, model: str, effort: str = TieBreakPrompt.EFFORT):
        self.client = client
        self.model = model
        self.effort = effort

    def _arguments(self, disputes: tuple[NumberDispute, ...]) -> dict:
        """the arguments of the call (ScanModelClient.call) besides the images"""
        return dict(model=self.model, system=TieBreakPrompt.system_text(), schema=TieBreakPrompt.schema(),
                    effort=self.effort, max_tokens=TieBreakPrompt.MAX_TOKENS,
                    text=TieBreakPrompt.user_text(list(disputes)))

    def decide(self, bands: tuple[bytes, ...], disputes: tuple[NumberDispute, ...], basis: str, rotation: int,
               name: str = "Seite", slot=None) -> PageTieBreak:
        answer = self.client.call(name, image_jpeg=bands[0], images=tuple(bands[1:]), **self._arguments(disputes),
                                  slot=slot)
        asked = {d.nr: d for d in disputes}
        decisions, seen = [], set()
        for item in answer.answer["entscheide"]:
            d = asked.get(item["nr"])
            if d is None or d.nr in seen:
                continue
            seen.add(d.nr)
            decisions.append({"nr": d.nr, "lesung": d.first or "", "pruefung": d.second or "",
                              "befund": item["befund"], "wert": str(item["wert"]).strip(),
                              "begruendung": item["begruendung"]})
        return PageTieBreak(model=answer.model, prompt_version=TieBreakPrompt.VERSION, basis=basis,
                            edge=TieBreakPrompt.BAND_EDGE, rotation=rotation % 360,
                            usage=UsageRecord.to_dict(answer.usage), usd=UsageRecord.usd(answer.usage),
                            datum=datetime.now().isoformat(timespec="seconds"), entscheide=tuple(decisions))
