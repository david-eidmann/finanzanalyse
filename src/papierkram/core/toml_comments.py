"""The comments of a TOML text (tomllib drops them): every '#' outside a string up to the end of its
line, in file order, whether on a line of its own or after a value. Used where a program rewrites a
TOML file someone may have annotated by hand, so the annotations can be carried over. Expects text
tomllib has accepted (strings are closed)."""
from __future__ import annotations


class TomlComments:
    @staticmethod
    def of(text: str) -> tuple[str, ...]:
        found = []
        i, n = 0, len(text)
        quote = None          # the open string's delimiter: '"', "'", '"""' or "'''"
        while i < n:
            c = text[i]
            if quote is None:
                if c == "#":
                    end = text.find("\n", i)
                    end = n if end < 0 else end
                    found.append(text[i:end].rstrip())
                    i = end
                    continue
                if c in "\"'":
                    quote = c * 3 if text.startswith(c * 3, i) else c
                    i += len(quote)
                    continue
                i += 1
                continue
            if c == "\\" and quote[0] == '"':
                i += 2          # an escape: the next character never closes the string
                continue
            if text.startswith(quote, i):
                i += len(quote)
                while len(quote) == 3 and i < n and text[i] == quote[0]:
                    i += 1      # up to two quotes may stand right before a closing '"""'
                quote = None
                continue
            i += 1
        return tuple(found)
