"""A form cannot be read, a template is invalid, a value does not fit or the target is refused (German message
with the field, the template file or the path)."""
from __future__ import annotations

from ..card_error import CardError


class FormError(CardError):
    """an unreadable form, a faulty template, a value that does not fit, a refused target"""
