"""compat32 without its Header wrapping: a header holding raw 8-bit bytes is returned as the
surrogate-escaped string, so HeaderDecoder can decode those bytes (UTF-8, else cp1252) instead
of getting the U+FFFD that str(Header) would already have put in their place."""
from __future__ import annotations

from email._policybase import Compat32


class RawHeaderPolicy(Compat32):
    def header_fetch_parse(self, name, value):
        return value
