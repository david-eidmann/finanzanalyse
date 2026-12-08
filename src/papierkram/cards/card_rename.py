"""A planned rename of a card: the card before and after, the account cards whose inhaber follow, whether a
signature folder moves."""
from __future__ import annotations

import dataclasses

from .card import Card


@dataclasses.dataclass
class CardRename:
    old: Card
    new: Card
    holders: list[Card]            # account cards whose inhaber changed
    signatures_moved: bool
