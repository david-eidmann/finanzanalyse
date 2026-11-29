"""The archive store refuses an operation (a different file under the stored name, a copy that does
not match its hash, a sidecar changed in the meantime)."""
from ..documents_error import DocumentsError


class ArchiveStoreError(DocumentsError):
    """an original or sidecar in daten/dokumente/ is not as expected"""
