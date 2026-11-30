"""One line of the 'dokumente mailtexte' report per conversation the run looked at: date range, parties,
subject, mails, characters of the reading text, the estimate and the measured cost of its call, the
rules that selected its mails (Conversation.rules), and its
state - in a preview: neu / gewachsen / schon im Archiv / würde scheitern (+ reason) / wartet; in a real
run: abgelegt / schon im Archiv / gescheitert (+ reason) / wartet; nicht lesbar in both."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from ..intake.intake_file_result import IntakeFileResult
from .conversation_standing import ConversationStanding

R = IntakeFileResult


@dataclass(frozen=True)
class ConversationRow:
    STORED, FAILED, WOULD_FAIL, WAITING, UNREADABLE = (
        "abgelegt", "gescheitert", "würde scheitern", "wartet", "nicht lesbar")
    _PREVIEW = {R.P_KNOWN: ConversationStanding.KNOWN, R.P_FAIL: WOULD_FAIL, R.P_TOO_LONG: WOULD_FAIL,
                R.P_PAID: WOULD_FAIL, R.P_WAIT: WAITING}
    _STATUS = {R.STORED: STORED, R.KNOWN: ConversationStanding.KNOWN, R.FAILED: FAILED, R.WAITING: WAITING,
               R.LEFT_OUT: R.LEFT_OUT}

    first: datetime | None
    last: datetime | None
    parties: tuple[str, ...]
    subject: str
    mails: int
    chars: int | None
    estimated_usd: Decimal | None
    measured_usd: Decimal | None
    state: str
    reason: str
    sha256: str
    mail_ids: tuple[int, ...]
    message_keys: tuple[str, ...]
    rules: tuple[str, ...] = ()

    @classmethod
    def of(cls, standing: ConversationStanding, chars: int | None, result: IntakeFileResult | None,
           dry_run: bool, reason: str = "") -> "ConversationRow":
        """result None: never reached the intake (reason says why: unreadable)"""
        c = standing.conversation
        if result is None:
            state = cls.UNREADABLE
        elif dry_run:
            state = standing.state if result.preview == R.P_NEW else cls._PREVIEW.get(result.preview, result.preview or "")
        else:
            state = cls._STATUS.get(result.status, result.status)
        if result is not None:
            reason = result.reason or (result.wait_reason or "" if state == cls.WAITING else "")
        return cls(first=c.first_date, last=c.last_date, parties=c.parties, subject=c.subject, mails=len(c.members),
                   chars=chars, estimated_usd=result.estimated_usd if result is not None else None,
                   measured_usd=result.cost_usd if result is not None else None, state=state, reason=reason or "",
                   sha256=(result.sha256 or "") if result is not None else "", mail_ids=c.mail_ids,
                   message_keys=c.message_keys, rules=c.rules)

    @property
    def failed(self) -> bool:
        return self.state in (self.FAILED, self.WOULD_FAIL, self.UNREADABLE)

    def line(self) -> str:
        span = self._day(self.first) if self.first == self.last or self.last is None else \
            f"{self._day(self.first)}–{self._day(self.last)}"
        cost = f", ~{self.usd(self.estimated_usd, 3)} USD" if self.estimated_usd is not None else ""
        chars = ", " + f"{self.chars:,}".replace(",", ".") + " Zeichen" if self.chars is not None else ""
        state = f"{self.state}: {self.reason}" if self.reason else self.state
        rules = f", Regel {', '.join(self.rules)}" if self.rules else ""
        return (f"{span}  {', '.join(self.parties) or '(unbekannt)'}  „{self.subject or '(ohne Betreff)'}“  "
                f"{self.mails} Mail(s){chars}{cost}{rules}  -> {state}")

    @staticmethod
    def usd(value: Decimal, places: int) -> str:
        """German decimal comma: 0,028"""
        return f"{value:.{places}f}".replace(".", ",")

    @staticmethod
    def _day(value: datetime | None) -> str:
        return f"{value:%d.%m.%Y}" if value is not None else "(ohne Datum)"

    def to_dict(self) -> dict:
        usd = lambda v: str(v.quantize(Decimal("0.0001"))) if v is not None else None
        iso = lambda v: v.isoformat() if v is not None else None
        return {"von": iso(self.first), "bis": iso(self.last), "parteien": list(self.parties), "betreff": self.subject,
                "mails": self.mails, "zeichen": self.chars, "geschaetzt_usd": usd(self.estimated_usd),
                "gemessen_usd": usd(self.measured_usd), "zustand": self.state, "grund": self.reason or None,
                "id": self.sha256 or None, "mail_ids": list(self.mail_ids), "message_ids": list(self.message_keys),
                "regeln": list(self.rules)}
