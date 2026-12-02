"""The grouping stops sending because the next call would cross the run budget. Not a failure: every answer
paid so far is cached, a new run (with a higher --budget) continues from there; the plan is not rewritten
from a half grouping."""
from ..scan_error import ScanError


class GroupingBudgetStop(ScanError):
    pass
