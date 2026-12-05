"""Expected failures of the batch path (German message with the failing case)."""
from ..documents_error import DocumentsError


class BatchError(DocumentsError):
    """the batch book or an answer file of the batch inbox is broken, a request cannot go into a batch, or
    submitting a batch ended unclear"""
