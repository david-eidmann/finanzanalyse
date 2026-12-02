"""Expected failures of the scan pipeline ('papierkram scan ...'), German message with the failing case."""
from ..documents_error import DocumentsError


class ScanError(DocumentsError):
    """a scanner feed, a record of the page cache or a step of 'scan lauf' is not as expected"""
