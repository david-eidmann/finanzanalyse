"""The local, deterministic proposal (no API): consecutive content pages of one pile belong together when
the evidence says so - shared reference values, printed page numbers that continue (in either direction:
the stack often ran reversed), same sender and date - and a printed 'page 1' after another 'page 1'
separates. Used to cut windows where a document boundary is likely, and as the fallback grouping of a
window whose model answer was unusable (then marked low confidence, never dropped). Inside a proposed
document the pages are put in printed order when every page carries a distinct number."""
from __future__ import annotations

import re

from .page_view import PageView


class LocalProposal:
    SAME_AT = 2          # evidence needed to keep two neighbouring pages together

    def documents(self, pages: list[PageView]) -> list[list[PageView]]:
        groups: list[list[PageView]] = []
        for page in pages:
            if groups and self.together(groups[-1][-1], page):
                groups[-1].append(page)
            else:
                groups.append([page])
        return [self.ordered(group) for group in groups]

    def starts(self, pages: list[PageView]) -> set[str]:
        """refs of the pages where a proposed document starts (in scan order)"""
        starts, previous = set(), None
        for page in pages:
            if previous is None or not self.together(previous, page):
                starts.add(page.ref)
            previous = page
        return starts

    def together(self, a: PageView, b: PageView) -> bool:
        return self.evidence(a, b) >= self.SAME_AT

    def evidence(self, a: PageView, b: PageView) -> int:
        score = 0
        if self._refs(a) & self._refs(b):
            score += 2
        na, nb = a.field("seite", None), b.field("seite", None)
        if isinstance(na, int) and isinstance(nb, int):
            if abs(na - nb) == 1:
                score += 2
            elif na == nb == 1:
                score -= 3
        sa, sb = self._sender(a), self._sender(b)
        if sa and sa == sb:
            score += 1
        da, db = a.field("datum"), b.field("datum")
        if da and da == db:
            score += 1
        if not a.field("absender") and not b.field("absender") and (a.field("anfang") == "nein"
                                                                       or b.field("anfang") == "nein"):
            score += 1          # continuation pages often carry neither sender nor date
        return score

    @staticmethod
    def ordered(group: list[PageView]) -> list[PageView]:
        numbers = [p.field("seite", None) for p in group]
        if len(group) > 1 and all(isinstance(n, int) for n in numbers) and len(set(numbers)) == len(numbers):
            return sorted(group, key=lambda p: p.field("seite"))
        return group

    @staticmethod
    def _refs(page: PageView) -> set[str]:
        values = set()
        for ref in page.field("referenzen", []) or []:
            value = re.sub(r"[\s./-]", "", str(ref.get("wert", ""))).lower()
            if len(value) >= 5:
                values.add(value)
        return values

    @staticmethod
    def _sender(page: PageView) -> str:
        words = re.findall(r"\w+", str(page.field("absender")).lower())
        words = [w for w in words if w not in ("der", "die", "das", "bev", "bevollmächtigter")]
        return words[0] if words else ""
