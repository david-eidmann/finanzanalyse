"""A link between two documents cannot be made or undone (German message naming the case)."""
from ..documents_error import DocumentsError


class VersionsError(DocumentsError):
    """link to itself, cycle, a pair Gunnar separated, nothing to separate, ..."""
