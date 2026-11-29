"""A file that is (or looks like) a bank statement: it never reaches the API (BankStatementGuard)."""
from .intake_error import IntakeError


class BankStatementError(IntakeError):
    """refused for the API: below a bank folder, recognised by banking, or it looks like a statement;
    it can only be stored with --lokal"""
