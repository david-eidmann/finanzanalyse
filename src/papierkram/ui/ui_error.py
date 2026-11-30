"""Expected failures of the ui module (German message with the failing case)."""
from ..core.errors import UserError


class UiError(UserError):
    """the page cannot start or answer: port taken, page missing, shortcut not created"""
