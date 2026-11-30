"""Errors of the analysis module (German message with the failing case, shown to Gunnar as is)."""
from __future__ import annotations

from ..core.errors import UserError


class AnalysisError(UserError):
    """an expected failure of the analysis: broken catalog or rule file, inconsistent input"""
