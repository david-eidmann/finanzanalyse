"""What a route gets of a request that passed the guard: the path, the values the route pattern captured
(e.g. 'id') and the query without the token. Value helpers raise RequestError (400) with a German text, so
routes never parse by hand."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from .request_error import RequestError


@dataclass(frozen=True)
class UiRequest:
    method: str
    path: str
    params: dict[str, str] = field(default_factory=dict)
    query: dict[str, list[str]] = field(default_factory=dict)

    def one(self, name: str, default: str | None = None) -> str | None:
        values = self.query.get(name)
        if not values:
            return default
        if len(values) > 1:
            raise RequestError(400, f"Parameter {name!r} darf nur einmal vorkommen.")
        return values[0]

    def all(self, name: str) -> list[str]:
        return list(self.query.get(name, []))

    def flag(self, name: str) -> bool:
        """'1' true, '0' or missing false"""
        value = self.one(name, "0")
        if value not in ("0", "1"):
            raise RequestError(400, f"Parameter {name!r} muss 0 oder 1 sein, nicht {value[:20]!r}.")
        return value == "1"

    def day(self, name: str, default: dt.date | None = None) -> dt.date | None:
        value = self.one(name)
        if value is None:
            return default
        if len(value) == 10:
            try:
                return dt.date.fromisoformat(value)
            except ValueError:
                pass
        raise RequestError(400, f"Parameter {name!r} muss ein Datum JJJJ-MM-TT sein, nicht {value[:20]!r}.")

    def number(self, name: str, default: int, low: int, high: int) -> int:
        value = self.one(name)
        if value is None:
            return default
        if not value.isascii() or not value.isdigit() or not low <= int(value) <= high:
            raise RequestError(400, f"Parameter {name!r} muss eine Zahl von {low} bis {high} sein, "
                                    f"nicht {value[:20]!r}.")
        return int(value)
