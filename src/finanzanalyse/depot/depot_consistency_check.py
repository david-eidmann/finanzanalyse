"""Cross-checks of an export; raises DepotConsistencyError naming the failing case."""
from __future__ import annotations

from decimal import Decimal

from ..core.money import Money
from .depot_errors import DepotConsistencyError
from .depot_export import DepotExport
from .depot_position import DepotPosition

CENT = Decimal("0.01")


class DepotConsistencyCheck:
    def verify(self, export: DepotExport) -> None:
        for p in export.positions:
            self._product(p, "Einstandswert", p.cost_price, p.cost_value_cents)
            self._product(p, "Gesamtwert", p.price, p.value_cents)
        total = sum(p.value_cents for p in export.positions)
        tolerance = len(export.positions)  # 1 cent per position
        if abs(total - export.total_value_cents) > tolerance:
            raise DepotConsistencyError(
                f"Summe der Positionswerte {Money.format(total)} weicht vom Gesamtdepotwert "
                f"{Money.format(export.total_value_cents)} ab (Toleranz {tolerance} Cent)")

    @staticmethod
    def _product(p: DepotPosition, what: str, unit_price: Decimal, stated_cents: int) -> None:
        """stated = quantity x unit price within 1 cent plus the rounding of the stated unit price"""
        expected = p.quantity * unit_price
        price_rounding = p.quantity * Decimal(1).scaleb(unit_price.as_tuple().exponent) / 2
        if abs(expected - Decimal(stated_cents) / 100) > CENT + price_rounding:
            raise DepotConsistencyError(
                f"{p.name} ({p.wkn}): {what} {Money.format(stated_cents)} passt nicht zu "
                f"Stück {p.quantity} x Preis {unit_price} = {expected:.4f} EUR")
