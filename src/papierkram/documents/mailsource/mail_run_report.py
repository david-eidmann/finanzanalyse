"""What 'dokumente mails' selected before the intake ran: the mails found, read and skipped, the
attachments taken and those skipped by reason, the mails that could not be read, and per staged
attachment (its path in staging) its sender domain. The intake's own report
(IntakeReport) says what became of each attachment; the attachments left out as boilerplate are
handed to it (IntakeReport.boilerplate: one group with the folder walk's, JSON 'beipack_ausgelassen')."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .mail_failure import MailFailure


@dataclass
class MailRunReport:
    EXCLUDED_SENDER = "Absender ausgeschlossen"
    EXCLUDED_ADDRESS = "Postfach ausgeschlossen"

    selection: str                                   # MailSelection.describe()
    mails_found: int = 0                             # mails with a wanted attachment the selection found
    mails_read: int = 0                              # read and staged
    mails_without: int = 0                           # no wanted attachment (not read at all)
    mails_excluded: int = 0                          # sender excluded
    mails_address_excluded: int = 0                  # sent or received by a shared mailbox ([mail] ohne_adresse)
    mails_folder_excluded: int = 0                   # only in folders without post ([mail] ohne_ordner: drafts ...)
    skipped: dict[str, int] = field(default_factory=dict)   # attachments skipped, by reason
    failures: list[MailFailure] = field(default_factory=list)
    domains: dict[Path, str] = field(default_factory=dict)    # staged attachment -> its sender domain
    boilerplate: list[str] = field(default_factory=list)      # attachments left out as Beipack (by name)

    @property
    def attachments(self) -> int:
        return len(self.domains)

    def skip(self, reason: str, count: int = 1) -> None:
        if count:
            self.skipped[reason] = self.skipped.get(reason, 0) + count

    def to_dict(self) -> dict:
        return {"auswahl": self.selection, "mails_gefunden": self.mails_found, "mails_gelesen": self.mails_read,
                "mails_ohne_passenden_anhang": self.mails_without, "mails_absender_ausgeschlossen": self.mails_excluded,
                "mails_adresse_ausgeschlossen": self.mails_address_excluded,
                "mails_ordner_ausgeschlossen": self.mails_folder_excluded,
                "anhaenge_ausgewaehlt": self.attachments, "anhaenge_ausgelassen": dict(self.skipped),
                "mails_nicht_lesbar": [f.to_dict() for f in self.failures]}
