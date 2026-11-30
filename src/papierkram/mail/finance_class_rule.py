"""One [[class]] of the finance rule file, compiled."""
from __future__ import annotations

from dataclasses import dataclass

from .keyword_matcher import KeywordMatcher


@dataclass(frozen=True)
class FinanceClassRule:
    name: str
    domains: tuple[str, ...]
    domain_weight: int
    keywords: KeywordMatcher
