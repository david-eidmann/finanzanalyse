"""A step of 'papierkram mail entwurf' failed: the German message names the case and whether a compose window
was left open (window_open: True = open, False = none open, None = cannot tell)."""
from __future__ import annotations

from ..mail_error import MailError


class DraftError(MailError):
    def __init__(self, message: str, window_open: bool | None = False):
        if window_open is True:
            message += " Das Verfassen-Fenster ist offen geblieben."
        elif window_open is None:
            message += " Ob ein Verfassen-Fenster offen ist, kann ich nicht sehen - bitte in Thunderbird nachsehen."
        super().__init__(message)
        self.window_open = window_open
