"""Another archive-writing run holds the run lock (ArchiveRunLock)."""
from .intake_error import IntakeError


class ArchiveRunBusyError(IntakeError):
    """a second archive-writing run was started while one runs - nothing done; the message names it"""
