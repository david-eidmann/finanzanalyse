"""Errors of the depot module (small marker classes that belong together, like core/errors.py)."""
from ..core.errors import UserError


class DepotFormatError(UserError):
    """the export file does not have the expected layout or contains an unparsable value"""


class DepotConsistencyError(UserError):
    """the figures of an export contradict each other (sum, quantity x price)"""


class DepotImportError(UserError):
    """the export cannot be stored (conflict with already stored data)"""
