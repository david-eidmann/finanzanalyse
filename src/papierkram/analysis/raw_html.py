"""Marker type for text that is already safe HTML (everything else gets escaped)."""
from __future__ import annotations


class RawHtml(str):
    __slots__ = ()
