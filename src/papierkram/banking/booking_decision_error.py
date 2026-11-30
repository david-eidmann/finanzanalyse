"""A booking decision (merge, confirm) that cannot be taken or applied - with the reason for Gunnar."""
from __future__ import annotations

from ..core.errors import UserError


class BookingDecisionError(UserError):
    pass
