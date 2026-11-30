"""Which file of a version group is the main document: the born-digital one (it has a text layer,
i.e. a textabdruck) before a scan; then the earlier intake day (eingang); then the smaller id.
A group that already has a main keeps it (a choice Gunnar made by hand stays) - unless that main is
a scan and a born-digital file joins: then the born-digital file takes over."""
from __future__ import annotations

from typing import Iterable

from ..archive.archived_document import ArchivedDocument


class MainChoice:
    @staticmethod
    def rank(d: ArchivedDocument) -> tuple:
        return not d.text_fingerprint, d.received_on, d.sha256

    @classmethod
    def of(cls, documents: Iterable[ArchivedDocument], current: ArchivedDocument | None = None) -> ArchivedDocument:
        best = min(documents, key=cls.rank)
        if current is not None and cls.rank(current)[0] <= cls.rank(best)[0]:
            return current
        return best
