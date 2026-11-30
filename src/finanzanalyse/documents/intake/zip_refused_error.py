"""A ZIP archive is refused as a whole: broken ('nicht_lesbar'), with a password ('passwort') or over a
limit of ZipLimits ('zu_gross'). The message names the archive and, for a limit, the number."""
from __future__ import annotations

from ..notfiled.not_filed_reason import NotFiledReason
from .intake_error import IntakeError


class ZipRefusedError(IntakeError):
    def __init__(self, reason: NotFiledReason, message: str):
        super().__init__(message)
        self.reason = reason
