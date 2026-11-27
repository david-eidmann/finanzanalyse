"""A small TOML serializer for the value types settings.toml uses (tomllib only reads)."""
from __future__ import annotations

import datetime
import json
import re

from .errors import ConfigError


class TomlWriter:
    _BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")

    @classmethod
    def value(cls, v) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, float):
            return repr(v)
        if isinstance(v, str):
            return json.dumps(v, ensure_ascii=False)  # JSON string escaping is a subset of TOML's
        if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
            return v.isoformat()
        if isinstance(v, list):
            return "[" + ", ".join(cls.value(x) for x in v) + "]"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{cls.key(k)} = {cls.value(x)}" for k, x in v.items()) + "}"
        raise ConfigError(f"Wert {v!r} ({type(v).__name__}) lässt sich nicht als TOML schreiben")

    @classmethod
    def key(cls, k: str) -> str:
        return k if cls._BARE_KEY.match(k) else json.dumps(k, ensure_ascii=False)

    @classmethod
    def table(cls, name: str, data: dict) -> list[str]:
        """lines of [name] with its scalar keys, followed by its sub tables and arrays of tables"""
        lines = [f"[{name}]"]
        nested = []
        for k, v in data.items():
            if isinstance(v, dict):
                nested.append((k, v))
            elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
                nested.append((k, v))
            else:
                lines.append(f"{cls.key(k)} = {cls.value(v)}")
        for k, v in nested:
            sub = f"{name}.{cls.key(k)}"
            if isinstance(v, dict):
                lines += [""] + cls.table(sub, v)
            else:
                for item in v:
                    body = cls.table(sub, item)
                    lines += ["", f"[[{sub}]]"] + body[1:]
        return lines
