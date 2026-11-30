"""What 'dokumente mailtexte --nicht-ausgewaehlt' shows (UnselectedMailSurvey): the reason counts of the
whole index, the mails of one reason (newest first, inside the window) and how many of that reason are
not listed because they are in a conversation or come from a bulk sender. lines(): German text, at most
`shown` mails (all with None); to_dict(): everything (JSON key 'nicht_ausgewaehlt')."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .unselected_mail import UnselectedMail


@dataclass(frozen=True)
class UnselectedMails:
    COMMAND = "papierkram dokumente mailtexte --nicht-ausgewaehlt"

    counts: dict[str, int]
    reason: str
    mails: list[UnselectedMail] = field(default_factory=list)
    in_conversation: int = 0            # of this reason, but a companion in a conversation (in its document)
    mass_sender: int = 0                # keine_regel from a [massenabsender] domain (judged by the rules)
    since: date | None = None
    until: date | None = None

    @classmethod
    def hint(cls, counts: dict[str, int]) -> str:
        """the counts per reason with the command - for the run's head and the list's summary"""
        reasons = ", ".join(f"{n} {r}" for r, n in sorted(counts.items(), key=lambda x: (-x[1], x[0])))
        return f"{reasons} - einzeln: '{cls.COMMAND} [--grund CODE]' (ohne --grund: keine_regel)"

    def lines(self, shown: int | None) -> list[str]:
        window = ""
        if self.since or self.until:
            window = f" ({self.since.isoformat() if self.since else '…'} bis " \
                     f"{self.until.isoformat() if self.until else '…'})"
        lines = ["Gunnar, nicht ausgewählt (nur gezählt, nicht auf der Liste 'nicht aufgenommen'): "
                 + (", ".join(f"{n} {r}" for r, n in sorted(self.counts.items(), key=lambda x: (-x[1], x[0])))
                    or "nichts") + "."]
        skipped = []
        if self.in_conversation:
            skipped.append(f"{self.in_conversation} stehen in einem Gespräch (mit dessen Dokument abgelegt "
                           "oder zurückgehalten)")
        if self.mass_sender:
            skipped.append(f"{self.mass_sender} von Massenabsendern ([massenabsender] in regeln/mailtexte.toml)")
        lines.append(f"Grund {self.reason}{window}: {len(self.mails)} Mail(s), neueste zuerst"
                     + (f"; nicht wiederholt: {', '.join(skipped)}" if skipped else "") + ".")
        listed = self.mails if shown is None else self.mails[:shown]
        lines += [f"  {m.line()}" for m in listed]
        if len(listed) < len(self.mails):
            lines.append(f"  … {len(self.mails) - len(listed)} ältere: mit --ausfuehrlich, --since/--until "
                         "oder --json.")
        if self.mails:
            lines.append("Ein Brief darunter: seine Anhänge holt 'papierkram dokumente mails --ids ID'; den Text nimmt "
                         "'dokumente mailtexte' erst, wenn eine Art ([[art]] in regeln/mailtexte.toml) auf den "
                         "Betreff passt.")
        return lines

    def to_dict(self) -> dict:
        return {"nicht_ausgewaehlt": {
            "gruende": dict(self.counts), "grund": self.reason,
            "seit": self.since.isoformat() if self.since else None,
            "bis": self.until.isoformat() if self.until else None,
            "im_gespraech": self.in_conversation, "massenabsender": self.mass_sender,
            "mails": [m.to_dict() for m in self.mails]}}
