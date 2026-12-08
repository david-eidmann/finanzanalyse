"""A card file or a change to a card is invalid; the message names the file and the field."""
from __future__ import annotations

from ..core.errors import UserError


class CardError(UserError):
    """an invalid card, an unknown card or a refused change (German message with file and field)"""
