"""One [[art]] of regeln/mailtexte.toml: a kind of mail recognised by words in the subject."""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MailKindRule:
    name: str
    pattern: re.Pattern            # the subject words, matched at a word start (case-insensitive)
    take: bool                     # aufnehmen
    from_mass_senders: bool        # massenabsender = "auch"
    finance_only: bool             # nur_finanzmails
    strong: bool                   # stark: beats the marketing-sender test

    def matches(self, bare_subject: str, finance: bool) -> bool:
        if self.finance_only and not finance:
            return False
        return self.pattern.search(bare_subject) is not None
