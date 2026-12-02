"""The grouping cannot pseudonymise a text-only call (a broken [pseudonym]/[privat] table in settings.toml,
an internal error while masking): the call is NOT sent, nothing is paid, the stage fails and the plan is not
rewritten (fail closed - an unmasked text never goes out, and no window falls back to a local proposal that
would then be filed). Cache hits are not affected: a run that finds every window cached never masks."""
from ..scan_error import ScanError


class GroupingPseudonymError(ScanError):
    """the message names the case, never a term"""
