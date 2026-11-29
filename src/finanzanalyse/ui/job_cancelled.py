"""Raised from a background job's progress callback to stop the computation (the server stops)."""
from .ui_error import UiError


class JobCancelled(UiError):
    pass
