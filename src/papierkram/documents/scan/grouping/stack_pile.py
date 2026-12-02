"""A pile: the page places between two separators (or the start/end of everything scanned) in scan order.
Documents never span a separator, so piles are grouped independently."""
from __future__ import annotations

from dataclasses import dataclass

from .page_view import PageView


@dataclass(frozen=True)
class StackPile:
    views: tuple[PageView, ...]
    ends_at_separator: bool         # False: the last pile, its separator is not scanned yet
