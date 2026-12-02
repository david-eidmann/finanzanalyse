"""What a tie-break settles on a page: per disputed place (NumberDisputes of the reading and the verification
reading) the value of record, and the transcript of record with those values.

A place is settled when the tie-break read a number there ('gelesen' with digits) - shown as the reading wrote
it when its digits equal that reading's, else the tie-break's own (third) value - or found no number there
('nicht_vorhanden'). Open: 'unleserlich', no answer, or an answer to other values than the current disputes.

The transcript: the reader's text with the settled values put in place (a value found absent is cut out). A
settled value the reader's text has no place for (only the verification has a number there) needs the
verification's text as the base instead; when both texts would need such an insertion, those places stay open
(named). Open places keep the base's value and are named with both alternatives (open_flags)."""
from __future__ import annotations

from .number_dispute import NumberDispute
from .number_disputes import NumberDisputes
from .page_tie_break import PageTieBreak

ABSENT = object()


class TieBreakSettlement:
    def __init__(self, first_text: str, second_text: str, tie_break: PageTieBreak):
        self.disputes = NumberDisputes.of(first_text, second_text)
        decisions = tie_break.by_number()
        self.values: dict[int, str | None] = {}         # nr -> value of record (None: no number there)
        self.open: list[tuple[NumberDispute, str]] = []  # (dispute, why)
        for d in self.disputes:
            decision = decisions.get(d.nr)
            if decision is None or decision["lesung"] != (d.first or "") or decision["pruefung"] != (d.second or ""):
                self.open.append((d, "ohne Entscheid"))
                continue
            value = self._value(d, decision)
            if value is ABSENT:
                self.open.append((d, "unleserlich"))
            else:
                self.values[d.nr] = value
        self.text = self._apply(first_text, second_text)

    @staticmethod
    def _value(d: NumberDispute, decision: dict):
        if decision["befund"] == "nicht_vorhanden":
            return None
        digits = NumberDispute.digits(decision["wert"])
        if decision["befund"] != "gelesen" or not digits:
            return ABSENT
        for written in (d.first, d.second):
            if written is not None and NumberDispute.digits(written) == digits:
                return written
        return decision["wert"].strip()

    def _apply(self, first_text: str, second_text: str) -> str:
        for side, text in (("first", first_text), ("second", second_text)):
            if not self._needs_insertion(side):
                return self._replace(side, text)
        for d in self.disputes:     # both texts lack a place: those disputes stay open, the reader's text is base
            if d.nr in self.values and d.first is None and self.values[d.nr] is not None:
                del self.values[d.nr]
                self.open.append((d, "nicht einsetzbar"))
        return self._replace("first", first_text)

    def _needs_insertion(self, side: str) -> bool:
        return any(getattr(d, side) is None and self.values.get(d.nr) is not None
                   for d in self.disputes if d.nr in self.values)

    def _replace(self, side: str, text: str) -> str:
        spans = sorted(((getattr(d, side + "_span"), self.values[d.nr]) for d in self.disputes
                        if d.nr in self.values and getattr(d, side + "_span") is not None), reverse=True)
        for (start, end), value in spans:
            text = text[:start] + (value or "") + text[end:]
        return text

    @property
    def settled(self) -> bool:
        return not self.open

    def open_flags(self) -> list[str]:
        """German, for doubt / the review page: the open places with both alternatives"""
        if not self.open:
            return []
        items = [f"{d.shown()} ({why})" for d, why in sorted(self.open, key=lambda x: x[0].nr)]
        return ["Drittlesung offen: " + "; ".join(items)]
