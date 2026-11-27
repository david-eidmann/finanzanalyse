"""One position line of the export (values as parsed; prices stay exact Decimals)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class DepotPosition:
    name: str
    wkn: str
    kind: str                 # Gattung as delivered: Aktie, ETF, Zertifikat, ...
    quantity: Decimal
    cost_price: Decimal       # per unit, incl. costs, EUR
    cost_value_cents: int
    price: Decimal            # per unit, EUR
    price_at: str             # ISO local time 'YYYY-MM-DDTHH:MM:SS'
    venue: str
    value_cents: int
    today_change_cents: int
    gain_cents: int
