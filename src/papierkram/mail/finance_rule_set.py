"""The editable finance rule file (finance_rules.toml), loaded, validated and compiled.

The file is the single source of the rules; its SHA-256 (fingerprint) is stored in the mail
index so a changed file triggers a re-classification of the whole index."""
from __future__ import annotations

import hashlib
import tomllib
from pathlib import Path

from .finance_class_rule import FinanceClassRule
from .keyword_matcher import KeywordMatcher
from .mail_error import MailError


class FinanceRuleSet:
    DEFAULT_PATH = Path(__file__).with_name("finance_rules.toml")
    WEIGHT_KEYS = ("domain", "subject", "attachment", "body", "penalty")

    def __init__(self, data: dict, source: str, fingerprint: str):
        self.source = source
        self.fingerprint = fingerprint
        try:
            self.min_score = self._int(data, "min_score")
            self.high_score = self._int(data, "high_score")
            weights = data["weights"]
            self.weights = {k: self._int(weights, k) for k in self.WEIGHT_KEYS}
            self.classes = [self._class(c) for c in data["class"]]
            exclude = data.get("exclude", {})
            self.exclude_domains = tuple(self._strings(exclude, "domains"))
            self.penalty_keywords = KeywordMatcher(self._strings(exclude, "subject_keywords"))
            signals = data.get("signals", {})
            self.signals = {name: KeywordMatcher(self._strings(signals, name)) for name in signals}
        except (KeyError, TypeError) as e:
            raise MailError(f"Regeldatei {source}: Eintrag fehlt oder hat falschen Typ ({e})") from None
        if not self.classes:
            raise MailError(f"Regeldatei {source}: keine [[class]] definiert")

    @classmethod
    def load(cls, path: Path | None = None) -> "FinanceRuleSet":
        path = Path(path or cls.DEFAULT_PATH)
        try:
            raw = path.read_bytes()
        except OSError as e:
            raise MailError(f"Regeldatei {path} nicht lesbar: {e}") from None
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
            raise MailError(f"Regeldatei {path}: {e}") from None
        return cls(data, str(path), hashlib.sha256(raw).hexdigest())

    # --- matching helpers --------------------------------------------------------------
    @staticmethod
    def domain_matches(domain: str, entries: tuple[str, ...]) -> str | None:
        """the first entry that matches the sender domain (suffix, or substring without a dot)"""
        if not domain:
            return None
        for entry in entries:
            if "." in entry:
                if domain == entry or domain.endswith("." + entry):
                    return entry
            elif entry in domain:
                return entry
        return None

    def domain_class(self, domain: str) -> str | None:
        """the class whose domain alone makes a mail finance relevant (domain_weight >= min_score) for this
        domain - the sender rule of FinanceFilter, offered for the other side of a mail (the recipients of a
        mail Gunnar wrote); an excluded domain and a class that counts only with a keyword (domain_weight below
        min_score: shops and platforms) give None"""
        domain = (domain or "").strip().lower()
        if not domain or self.domain_matches(domain, self.exclude_domains):
            return None
        return next((rule.name for rule in self.classes
                     if rule.domain_weight >= self.min_score and self.domain_matches(domain, rule.domains)), None)

    # --- validation --------------------------------------------------------------------
    def _class(self, table: dict) -> FinanceClassRule:
        name = table["name"]
        if not isinstance(name, str) or not name:
            raise TypeError("class.name")
        weight = table.get("domain_weight", self.weights["domain"])
        if isinstance(weight, bool) or not isinstance(weight, int):
            raise TypeError(f"class {name}: domain_weight")
        return FinanceClassRule(name, tuple(d.lower() for d in self._strings(table, "domains")), weight,
                                KeywordMatcher(self._strings(table, "keywords")))

    @staticmethod
    def _strings(table: dict, key: str) -> list[str]:
        value = table.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise TypeError(f"{key}: Liste von Texten erwartet")
        return value

    @staticmethod
    def _int(table: dict, key: str) -> int:
        value = table[key]
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{key}: ganze Zahl erwartet")
        return value
