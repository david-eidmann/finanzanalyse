"""A signature image is refused: not Gunnar's own card, no ink found, unreadable picture or PDF area."""
from __future__ import annotations

from ..card_error import CardError


class SignatureError(CardError):
    """a refused or unusable signature image (German message)"""
