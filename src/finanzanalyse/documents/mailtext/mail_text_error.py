"""Expected failures of 'dokumente mailtexte' (German message with the failing case)."""
from ..documents_error import DocumentsError


class MailTextError(DocumentsError):
    """regeln/mailtexte.toml or a selection value is not as expected"""
