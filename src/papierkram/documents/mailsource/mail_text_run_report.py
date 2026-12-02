"""What 'dokumente mailtexte' selected and did around the intake: the selection counts (whole index), the
held-back conversations (with their standing: a held-back one archived locally gets no list entry), the
conversations the run judged (free ones, or the held-back ones with --nur-zurueckgehaltene) by standing,
how many new ones --limit left for a later run, one row per conversation that was staged or could not
be read, and the version links of the reconciliation (real run); the private name list (pattern as
written, origin), how many conversations were read for it, the new or grown conversations that go the
local path because of it (local_only: certain, or after classification - familie, unklar, fehler - or
'offen' in a preview) and those a classification cleared for the normal path (cleared), the
classification calls and their cost - pattern and verdict only, never the text that hit; with the switch
[pseudonym] familiengespraeche_zur_api on, the name hits that take the pseudonymised header call
(pseudonymised).
JSON key 'mailtexte'."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from ..mailtext.held_back import HeldBack
from ..mailtext.selection_counts import SelectionCounts
from ..versions.version_link import VersionLink
from .conversation_content_check import ConversationContentCheck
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
    name_patterns: list[tuple[str, str]] = field(default_factory=list)   # private name list: (pattern, origin)
    name_read: int = 0                         # conversations read for the name check
    local_only: list[tuple[HeldBack, ConversationStanding]] = field(default_factory=list)   # handle 'name'
    cleared: list[tuple[tuple, ConversationStanding]] = field(default_factory=list)   # ((conv, pattern, name), s)
    pseudonymised: list[tuple[tuple, ConversationStanding]] = field(default_factory=list)   # switch on: ((conv, pattern, ''), s)
    classification: tuple = (0, Decimal(0), Decimal(0), "")   # calls, spent USD, estimate per call, why stopped
    classify_only: bool = False                # --nur-einordnen: nothing staged or stored

    CERTAIN, CLASSIFIED, PENDING, UNCHECKED = "sicher", "eingeordnet", "offen", "ungeprueft"

    def local_group(self, group: str) -> list[tuple[HeldBack, ConversationStanding]]:
        """sicher: name next to the family name; offen: preview, not classified yet; ungeprueft: not readable
        for the check (fail closed); eingeordnet: the rest"""
        def of(h: HeldBack) -> str:
            if h.verdict == ConversationContentCheck.UNREADABLE:
                return self.UNCHECKED
            return self.CERTAIN if not h.verdict else self.PENDING if h.verdict == "offen" else self.CLASSIFIED
        return [(h, s) for h, s in self.local_only if of(h) == group]

    @property
    def pending_estimate(self) -> Decimal:
        return self.classification[2] * len(self.local_group(self.PENDING))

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
                       "nicht_lesbar": len(self.unreadable), "nur_lokal_wegen_name": len(self.local_only),
                       "auf_namen_gelesen": self.name_read, "einordnungen": self.classification[0],
                       "pseudonymisiert_wegen_name": len(self.pseudonymised)},
            "zurueckgehalten": [self._held(h, s) for h, s in self.held_back],
            "gespraeche": [r.to_dict() for r in self.rows],
            "fassungen": [link.to_dict() for link in self.links], "hinweise": list(self.notes),
            "haelt_nichts_zurueck": [{"muster": m, "herkunft": o} for m, o in self.unused_holds],
            "nur_lokal_wegen_name": {
                group: [{"muster": h.pattern, "herkunft": h.origin, "einordnung": h.verdict or None,
                         "betreff": h.conversation.subject, "gleicher_betreff": h.through_subject or None}
                        for h, _ in self.local_group(group)]
                for group in (self.CERTAIN, self.CLASSIFIED, self.PENDING, self.UNCHECKED)},
            "pseudonymisiert_wegen_name": [{"muster": pattern, "betreff": c.subject}
                                           for (c, pattern, _), _ in self.pseudonymised],
            "freigegeben_nach_einordnung": [{"muster": pattern, "vorname": name, "betreff": c.subject}
                                            for (c, pattern, name), _ in self.cleared],
            "einordnung": {"aufrufe": self.classification[0], "kosten_usd": str(self.classification[1]),
                           "geschaetzt_offen_usd": str(self.pending_estimate),
                           "gestoppt": self.classification[3] or None, "nur_einordnen": self.classify_only}}}

    @staticmethod
    def _held(held: HeldBack, standing: ConversationStanding) -> dict:
        c = held.conversation
        iso = lambda v: v.isoformat() if v is not None else None
        return {"muster": held.pattern, "griff": held.handle, "herkunft": held.origin, "betreff": c.subject,
                "mails": len(c.members), "von": iso(c.first_date), "bis": iso(c.last_date),
                "im_archiv": standing.known, "entfernt": standing.state == ConversationStanding.REMOVED,
                "gleicher_betreff": held.through_subject or None}
