"""Expected failures of the intake (German, with the file name)."""
from ..documents_error import DocumentsError


class IntakeError(DocumentsError):
    """a source cannot be taken in, or its source cannot be released after storing"""
