"""Chunk labels, derived (never stored): the chunk of a document is the next separator after its LAST page in
scan order (mode "danach", Gunnar's stack) or the last separator before its FIRST page (mode "davor").
Without such a separator the document is open; a later scan day that brings the separator closes it
(hindsight: the label is recomputed from the global sequence every time). The label is the manual value
in the plan (PlanSeparator) or else the reading of the slip (kuerzel, bereich_text)."""
from __future__ import annotations

import bisect

from ..scan_error import ScanError
from .chunk_label import ChunkLabel


class ChunkLabels:
    MODES = ("danach", "davor")

    def __init__(self, views, statuses, plan, mode: str = "danach"):
        if mode not in self.MODES:
            raise ScanError(f"[scan] trenner = {mode!r} unbekannt (erlaubt: danach, davor)")
        self.mode = mode
        self.plan = plan
        by_position = {v.position: v for v in views}
        # a slip has two sides (both 'trenner'): adjacent separator pages are one slip
        self._slips: list[list] = []
        for status in statuses:
            if status.status != "trenner":
                continue
            if self._slips and self._slips[-1][-1].position == status.position - 1:
                self._slips[-1].append(by_position[status.position])
            else:
                self._slips.append([by_position[status.position]])
        self._positions = [slip[0].position for slip in self._slips]
        self._doc_span: dict[int, tuple[int, int]] = {}
        for status in statuses:
            if status.status == "dokument":
                low, high = self._doc_span.get(status.document, (status.position, status.position))
                self._doc_span[status.document] = (min(low, status.position), max(high, status.position))

    def label(self, nr: int) -> ChunkLabel:
        span = self._doc_span.get(nr)
        if span is None:
            return ChunkLabel()
        if self.mode == "danach":
            i = bisect.bisect_right(self._positions, span[1])
            slip = self._slips[i] if i < len(self._slips) else None
        else:
            i = bisect.bisect_left(self._positions, span[0]) - 1
            slip = self._slips[i] if i >= 0 else None
        if slip is None:
            return ChunkLabel()
        return self.slip_label(slip)

    def slip_label(self, slip) -> ChunkLabel:
        """manual label of any side > the side whose reading has a kuerzel > the first side"""
        for view in slip:
            manual = self.plan.separator(view.hash)
            if manual is not None:
                return ChunkLabel(code=manual.code, text=manual.text, separator=view.hash, separator_ref=view.ref)
        view = next((v for v in slip if str(v.field("kuerzel")).strip()), slip[0])
        return ChunkLabel(code=str(view.field("kuerzel")).strip(), text=str(view.field("bereich_text")).strip(),
                          separator=view.hash, separator_ref=view.ref)

    def separators(self) -> list[ChunkLabel]:
        """one label per slip, in scan order"""
        return [self.slip_label(slip) for slip in self._slips]
