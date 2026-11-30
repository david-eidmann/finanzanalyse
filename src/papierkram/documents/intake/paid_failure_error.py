"""The content of a file was sent to the API before, paid for, and not archived (document_paid_failure):
the intake does not send it again without '--nochmal' - refused locally, nothing sent."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .intake_error import IntakeError

if TYPE_CHECKING:
    from ..notfiled.paid_failure import PaidFailure


class PaidFailureError(IntakeError):
    def __init__(self, message: str, failure: "PaidFailure"):
        super().__init__(message)
        self.failure = failure
