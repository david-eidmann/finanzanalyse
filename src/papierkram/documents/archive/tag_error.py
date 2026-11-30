"""A tag that cannot be used (nothing left after normalising)."""
from ..documents_error import DocumentsError


class TagError(DocumentsError):
    """a tag text has no letters or digits"""
