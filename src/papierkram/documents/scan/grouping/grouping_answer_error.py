"""A model answer of the grouping that loses, invents or repeats a page (a paid failure: its pages stay as
the local proposal, marked low confidence, never dropped)."""
from ..scan_error import ScanError


class GroupingAnswerError(ScanError):
    pass
