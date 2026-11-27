"""A parsed depot export: header, total and positions."""
from __future__ import annotations

from dataclasses import dataclass

from .depot_position import DepotPosition


@dataclass(frozen=True)
class DepotExport:
    depot_number: str
    owner: str
    view: str
    exported_at: str          # ISO local time 'YYYY-MM-DDTHH:MM:SS' (Europe/Berlin, as in the file)
    total_value_cents: int
    total_gain_cents: int
    total_today_cents: int
    positions: tuple[DepotPosition, ...]
