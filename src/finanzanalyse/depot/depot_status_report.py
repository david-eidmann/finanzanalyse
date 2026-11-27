"""Builds the status of one depot (latest snapshot, change vs. the previous one) as plain data."""
from __future__ import annotations

from decimal import Decimal

from .repository import DepotRepository

MICRO = Decimal(1_000_000)


class DepotStatusReport:
    def __init__(self, repo: DepotRepository):
        self.repo = repo

    def build(self, account) -> dict:
        snaps = self.repo.latest_snapshots(account["id"], 2)
        latest = snaps[0]
        rows = self.repo.positions(latest["id"])
        total = latest["total_value_cents"]
        positions = [{
            "wkn": r["wkn"], "name": r["name"], "kind": r["kind"], "quantity": r["quantity"],
            "cost_price": str(Decimal(r["cost_price_micro"]) / MICRO), "cost_value_cents": r["cost_value_cents"],
            "price": str(Decimal(r["price_micro"]) / MICRO), "price_at": r["price_at"], "venue": r["venue"],
            "value_cents": r["value_cents"], "today_change_cents": r["today_change_cents"],
            "gain_cents": r["gain_cents"],
            "gain_percent": self._percent(r["gain_cents"], r["cost_value_cents"]),
            "share_percent": self._percent(r["value_cents"], total),
        } for r in rows]
        cost_total = sum(r["cost_value_cents"] for r in rows)
        out = {
            "depot": account["account_number"], "owner": account["owner"], "exported_at": latest["exported_at"],
            "total_value_cents": total, "cost_value_cents": cost_total,
            "gain_cents": latest["total_gain_cents"], "gain_percent": self._percent(latest["total_gain_cents"], cost_total),
            "today_change_cents": latest["total_today_cents"], "positions": positions, "previous": None,
        }
        if len(snaps) > 1:
            out["previous"] = self._change(snaps[1], latest, rows)
        return out

    def _change(self, previous, latest, latest_rows) -> dict:
        before = {r["wkn"]: r for r in self.repo.positions(previous["id"])}
        now = {r["wkn"]: r for r in latest_rows}
        changes = []
        for wkn in sorted(set(before) | set(now)):
            b, n = before.get(wkn), now.get(wkn)
            changes.append({
                "wkn": wkn, "name": (n or b)["name"],
                "quantity_before": b["quantity"] if b else None, "quantity_after": n["quantity"] if n else None,
                "value_change_cents": (n["value_cents"] if n else 0) - (b["value_cents"] if b else 0)})
        diff = latest["total_value_cents"] - previous["total_value_cents"]
        return {"exported_at": previous["exported_at"], "total_value_cents": previous["total_value_cents"],
                "total_change_cents": diff,
                "total_change_percent": self._percent(diff, previous["total_value_cents"]),
                "positions": [c for c in changes
                              if c["quantity_before"] != c["quantity_after"] or c["value_change_cents"]]}

    @staticmethod
    def _percent(part: int, whole: int) -> float | None:
        """display only (never stored): two decimals"""
        return round(part * 100 / whole, 2) if whole else None
