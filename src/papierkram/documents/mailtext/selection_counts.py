"""The numbers of a selection over the whole index (before --since/--until/--ids and holding back):
seeds, companions, the reason counts of the mails not selected, seeds per account and per rule that
took them, address-excluded mails and the document count by the study's conversation rule."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SelectionCounts:
    seeds: int = 0
    companions: int = 0
    by_reason: dict[str, int] = field(default_factory=dict)     # reason -> mails (not selected)
    by_account: dict[str, int] = field(default_factory=dict)    # account -> seeds
    address_dropped: int = 0
    study_rule_documents: int = 0
    by_rule: dict[str, int] = field(default_factory=dict)       # rule (kind, korrespondent ...) -> seeds

    def to_dict(self) -> dict:
        return {"ausgewaehlt": self.seeds, "begleitmails": self.companions, "gruende": dict(self.by_reason),
                "konten": dict(self.by_account), "adresse_ausgeschlossen": self.address_dropped,
                "dokumente_nach_studie": self.study_rule_documents, "regeln": dict(self.by_rule)}
