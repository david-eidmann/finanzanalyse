"""A small TOML serializer for the value types settings.toml uses (tomllib only reads).

Texts are written as basic strings with every escape TOML requires: '"' and '\\', the control
characters U+0000-U+001F and U+007F (short forms \\b \\t \\n \\f \\r, else \\uXXXX). A lone surrogate
cannot be written in UTF-8 at all and is a TomlValueError naming the position."""
from __future__ import annotations

import datetime
import re

from .errors import TomlValueError


class TomlWriter:
    _BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")
    _SHORT = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}
    _NEEDS_ESCAPE = re.compile(r'["\\\x00-\x1f\x7f]')
    _SURROGATE = re.compile(r"[\ud800-\udfff]")

    @classmethod
    def value(cls, v) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, int):
            return str(v)
        if isinstance(v, float):
            return repr(v)
        if isinstance(v, str):
            return cls.string(v)
        if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
            return v.isoformat()
        if isinstance(v, list):
            return "[" + ", ".join(cls.value(x) for x in v) + "]"
        if isinstance(v, dict):
            return "{" + ", ".join(f"{cls.key(k)} = {cls.value(x)}" for k, x in v.items()) + "}"
        raise TomlValueError(f"Wert {v!r} ({type(v).__name__}) lässt sich nicht als TOML schreiben")

    @classmethod
    def string(cls, text: str) -> str:
        """text as a TOML basic string"""
        bad = cls._SURROGATE.search(text)
        if bad:
            raise TomlValueError(f"Text {text[:40]!r}: Zeichen {ord(bad.group()):#06x} an Stelle {bad.start() + 1} "
                                 "ist ein einzelnes Ersatzzeichen (Surrogat) und lässt sich nicht speichern")
        return '"' + cls._NEEDS_ESCAPE.sub(cls._escape, text) + '"'

    @classmethod
    def _escape(cls, match: re.Match) -> str:
        c = match.group()
        return cls._SHORT.get(c) or f"\\u{ord(c):04x}"   # lower case, as the earlier json-based writer

    @classmethod
    def key(cls, k: str) -> str:
        return k if cls._BARE_KEY.match(k) else cls.string(k)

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
