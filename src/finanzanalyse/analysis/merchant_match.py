"""The merchant an intermediary booking names, as read by an Intermediary."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MerchantMatch:
    spelling: str                  # raw spelling of the merchant; its normalised form becomes the key
    source: str                    # German: where it was read ('Verwendungszweck', 'Name', 'Dienst', 'Vorgabe')
    name: str | None = None        # fixed display name (services, fallback); None: built from the spellings
