"""Expected failures of the documents module (German message with the failing case)."""
from ..core.errors import FinanzError


class DocumentsError(FinanzError):
    """a file name, an Akte, the akten/ tree or an inbox item is not as expected"""
