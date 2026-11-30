"""Expected failures of 'dokumente mails' (German message with the failing case)."""
from ..documents_error import DocumentsError


class MailSourceError(DocumentsError):
    """a selection flag, the staging folder or a staged attachment is not as expected"""
