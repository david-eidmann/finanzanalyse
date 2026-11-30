"""A PDF of the bank that is no statement (letter, terms, information sheet): skipped, not parsed."""
from ..bank_file_error import BankFileError


class NotAStatementError(BankFileError):
    """the PDF has no statement title; nothing in it is a booking"""
