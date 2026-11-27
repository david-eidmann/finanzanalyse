"""Errors of the depot module (small marker classes that belong together, like core/errors.py)."""
from ..core.errors import FinanzError


class DepotFormatError(FinanzError):
    """the export file does not have the expected layout or contains an unparsable value"""


class DepotConsistencyError(FinanzError):
    """the figures of an export contradict each other (sum, quantity x price)"""


class DepotImportError(FinanzError):
    """the export cannot be stored (conflict with already stored data)"""
