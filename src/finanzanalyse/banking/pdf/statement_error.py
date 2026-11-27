"""A PDF statement cannot be imported: unreadable layout, or it does not add up."""
from ..bank_file_error import BankFileError


class StatementError(BankFileError):
    """the statement is refused as a whole; the message names file, statement and failing case"""
