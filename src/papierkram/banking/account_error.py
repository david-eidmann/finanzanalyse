"""Errors of 'papierkram konto ...': unknown or ambiguous account, closing date that contradicts the data."""
from ..core.errors import UserError


class AccountError(UserError):
    """an account cannot be found or closed as asked (German message with the failing case)"""
