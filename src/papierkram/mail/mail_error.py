"""Expected failures of the mail module (German message with the failing case, shown to Gunnar)."""
from ..core.errors import UserError


class MailError(UserError):
    """profile, index, rule file or message lookup failed"""
