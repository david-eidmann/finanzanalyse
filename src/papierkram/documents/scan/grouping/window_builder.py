"""Cuts the global page sequence into piles (at separators) and a pile into windows for the model.

A window takes the next `size` pages of the pile that are still to be placed - across feed boundaries -
and ends, where possible, just before a page where the local proposal sees a document start (searched in
the last `overlap` pages), so a window rarely cuts a document. The pages of documents the model leaves
open at the end of a window (any page in the last `overlap` offered pages) are offered again at the start
of the next window (Grouper), so a document whose last page slipped into the next PDF or two pages that
swapped places are still found together."""
from __future__ import annotations

from .grouping_window import GroupingWindow
from .page_view import PageView
from .stack_pile import StackPile


class WindowBuilder:
    EMPTY_MARKERS = ("leere Seite", "Sichtschutzmuster")

    def __init__(self, size: int = 40, overlap: int = 6):
        if size < 2 or not 0 <= overlap < size:
            raise ValueError(f"window size {size} / overlap {overlap}")
        self.size = size
        self.overlap = overlap

    @staticmethod
    def piles(views: list[PageView], separators: set[str]) -> list[StackPile]:
        piles, current = [], []
        for view in views:
            if view.hash in separators:
                if current:
                    piles.append(StackPile(tuple(current), True))
                current = []
            else:
                current.append(view)
        if current:
            piles.append(StackPile(tuple(current), False))
        return piles

    def window(self, pile: StackPile, pending: list[PageView], markers: dict[str, str],
               starts: set[str]) -> GroupingWindow:
        """pending: the pile's pages still to be placed, scan order (non-empty); markers: text per page hash
        for the places that are not offered; starts: refs where the local proposal starts a document"""
        chosen = pending[:self.size]
        if len(pending) > self.size:
            for cut in range(self.size, self.size - self.overlap - 1, -1):
                if cut > 1 and pending[cut].ref in starts:
                    chosen = pending[:cut]
                    break
        rest = len(pending) > len(chosen)
        first, last = chosen[0].position, chosen[-1].position
        span = tuple(v for v in pile.views if first <= v.position <= last)
        offered = {v.position for v in chosen}
        window_markers = tuple((v.position, markers.get(v.hash, "nicht angeboten"))
                               for v in span if v.position not in offered)
        # the window starts the pile when only empty places lie before it
        pile_start = all(markers.get(v.hash, "").startswith(self.EMPTY_MARKERS)
                         for v in pile.views if v.position < first)
        return GroupingWindow(span=span, offered=tuple(chosen), markers=window_markers, pile_start=pile_start,
                              pile_end=not rest and pile.ends_at_separator,
                              scans_end=not rest and not pile.ends_at_separator)
