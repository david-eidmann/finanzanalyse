"""What PrivateNames found in a text: the first pattern that hit, whether the hit is certain (the
first name next to the family name, or a pattern that holds the family name itself) and, for an
ambiguous hit, the listed names that hit and the excerpts around them (NameExcerpts) - the only text a
name classification call may see. Never written into reports or logs."""
from __future__ import annotations

from dataclasses import dataclass

from .name_pattern import NamePattern


@dataclass(frozen=True)
class NameFinding:
    pattern: NamePattern
    certain: bool
    first_names: tuple[str, ...] = ()
    excerpts: tuple[str, ...] = ()
