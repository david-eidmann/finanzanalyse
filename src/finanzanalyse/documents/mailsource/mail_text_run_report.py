"""What 'dokumente mailtexte' selected and did around the intake: the selection counts (whole index), the
held-back conversations (with their standing: a held-back one archived locally gets no list entry), the
conversations the run judged (free ones, or the held-back ones with --nur-zurueckgehaltene) by standing,
how many new ones --limit left for a later run, one row per conversation that was staged or could not
be read, and the version links of the reconciliation (real run). JSON key 'mailtexte'."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..mailtext.held_back import HeldBack
from ..mailtext.selection_counts import SelectionCounts
from ..versions.version_link import VersionLink
from .conversation_row import ConversationRow
from .conversation_standing import ConversationStanding


@dataclass
class MailTextRunReport:
    counts: SelectionCounts
    held_back: list[tuple[HeldBack, ConversationStanding]] = field(default_factory=list)
    judged: list[ConversationStanding] = field(default_factory=list)   # the pool this run takes from
    held_only: bool = False                    # --nur-zurueckgehaltene: judged = the held-back ones
    left_for_later: int = 0                    # new or grown, cut by --limit (not looked at)
    rows: list[ConversationRow] = field(default_factory=list)
    links: list[VersionLink] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    unused_holds: list[tuple[str, str]] = field(default_factory=list)   # (id or Message-ID, origin) holding nothing

    def count(self, state: str) -> int:
        return sum(1 for s in self.judged if s.state == state)

    @property
    def unreadable(self) -> list[ConversationRow]:
        return [r for r in self.rows if r.state == ConversationRow.UNREADABLE]

    def to_dict(self) -> dict:
        S = ConversationStanding
        return {"mailtexte": {
            "auswahl": self.counts.to_dict(), "nur_zurueckgehaltene": self.held_only,
            "anzahl": {"gespraeche": len(self.judged), "zurueckgehalten": len(self.held_back),
                       "schon_im_archiv": self.count(S.KNOWN), "neu": self.count(S.NEW),
                       "gewachsen": self.count(S.GROWN), "entfernt": self.count(S.REMOVED),
                       "spaeter": self.left_for_later,
                       "nicht_lesbar": len(self.unreadable)},
            "zurueckgehalten": [self._held(h, s) for h, s in self.held_back],
            "gespraeche": [r.to_dict() for r in self.rows],
            "fassungen": [link.to_dict() for link in self.links], "hinweise": list(self.notes),
            "haelt_nichts_zurueck": [{"muster": m, "herkunft": o} for m, o in self.unused_holds]}}

    @staticmethod
    def _held(held: HeldBack, standing: ConversationStanding) -> dict:
        c = held.conversation
        iso = lambda v: v.isoformat() if v is not None else None
        return {"muster": held.pattern, "griff": held.handle, "herkunft": held.origin, "betreff": c.subject,
                "mails": len(c.members), "von": iso(c.first_date), "bis": iso(c.last_date),
                "im_archiv": standing.known, "entfernt": standing.state == ConversationStanding.REMOVED,
                "gleicher_betreff": held.through_subject or None}
