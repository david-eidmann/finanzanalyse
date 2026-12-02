"""Expected failures of the local scan pre-work (German message with the failing case)."""
from ...documents_error import DocumentsError


class LocalScanError(DocumentsError):
    """a scanner PDF cannot be read or rendered, or stored local findings are invalid"""
