"""Errors of the banking module (German message with the failing case)."""
from ..core.errors import UserError


class BankFileError(UserError):
    """a bank file cannot be imported: unknown or rejected format, unreadable row"""
