"""One decision of Gunnar on a reported booking, keyed on values that survive a rebuild of the
database from the raw files: the file rows ('<sha256 of the file>:<line>') that list the booking,
never the booking id (ids depend on the import history).

    merge     rows and other_rows belong to one booking (a re-dated or doubled payment)
    real      the booking of rows is real although the exports in files (sha256) do not list it
    distinct  rows and other_rows are two different payments (no merge candidate, no open case)

note (day and amount) and decided_at only help Gunnar read state.toml."""
from __future__ import annotations

import dataclasses
import re

from .booking_decision_error import BookingDecisionError


@dataclasses.dataclass(frozen=True)
class BookingDecision:
    MERGE, REAL, DISTINCT = "merge", "real", "distinct"
    KINDS = (MERGE, REAL, DISTINCT)
    _ROW = re.compile(r"^[0-9a-f]{64}:[1-9][0-9]*$")
    _SHA = re.compile(r"^[0-9a-f]{64}$")

    kind: str
    account: str                       # account.storage_key, e.g. 'sparkasse/4711'
    rows: tuple[str, ...]
    other_rows: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    note: str = ""
    decided_at: str = ""

    def __post_init__(self):
        if self.kind not in self.KINDS:
            raise BookingDecisionError(f"Entscheidung mit unbekannter Art {self.kind!r}")
        bad = [r for r in self.rows + self.other_rows if not self._ROW.match(r)]
        bad += [f for f in self.files if not self._SHA.match(f)]
        if bad or not self.rows or not self.account:
            raise BookingDecisionError(f"Entscheidung {self.kind} ({self.note}) ist unvollständig oder hat "
                                       f"ungültige Dateizeilen: {bad[:2]}")
        if (self.kind == self.REAL) != bool(self.files) or (self.kind == self.REAL) == bool(self.other_rows):
            raise BookingDecisionError(f"Entscheidung {self.kind} ({self.note}): 'real' braucht files, "
                                       "'merge'/'distinct' brauchen other_rows")

    @staticmethod
    def row_key(sha256: str, line: int) -> str:
        return f"{sha256}:{line}"

    @classmethod
    def from_dict(cls, data: dict) -> "BookingDecision":
        if not isinstance(data, dict):
            raise BookingDecisionError(f"Entscheidung {data!r}: Tabelle erwartet")
        unknown = set(data) - {f.name for f in dataclasses.fields(cls)}
        if unknown:
            raise BookingDecisionError(f"Entscheidung mit unbekannten Schlüsseln {sorted(unknown)}")
        try:
            return cls(kind=data["kind"], account=data["account"], rows=tuple(data["rows"]),
                       other_rows=tuple(data.get("other_rows", ())), files=tuple(data.get("files", ())),
                       note=str(data.get("note", "")), decided_at=str(data.get("decided_at", "")))
        except (KeyError, TypeError) as e:
            raise BookingDecisionError(f"Entscheidung {data!r} unvollständig: {e}") from e

    def to_dict(self) -> dict:
        out = {"kind": self.kind, "account": self.account, "note": self.note, "decided_at": self.decided_at,
               "rows": list(self.rows)}
        if self.other_rows:
            out["other_rows"] = list(self.other_rows)
        if self.files:
            out["files"] = list(self.files)
        return out

    def same_as(self, other: "BookingDecision") -> bool:
        """the same decision taken again (time and note do not count)"""
        return (self.kind, self.account, set(self.rows), set(self.other_rows), set(self.files)) == \
            (other.kind, other.account, set(other.rows), set(other.other_rows), set(other.files)) or \
            (self.kind != self.REAL and (self.kind, self.account, set(self.rows), set(self.other_rows)) ==
             (other.kind, other.account, set(other.other_rows), set(other.rows)))
