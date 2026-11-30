"""A table while HtmlTextParser reads it: its rows, each row a list of cells, each cell the list of text
lines inside it. Text between cells goes to `stray`. has_inner: another table sits inside it (layout).

The cells sit on the real grid: a cell with colspan is followed by empty cells for the columns it covers,
a cell with rowspan leaves an empty cell at its columns in the rows below, so no value moves under
another column's header."""
from __future__ import annotations


class HtmlTableFrame:
    MAX_SPAN = 1000

    def __init__(self):
        self.rows: list[list[list[str]]] = []
        self.stray: list[str] = []
        self.has_inner = False
        self._current: list[str] | None = None
        self._carry: dict[int, int] = {}      # column -> rows below that still hold a placeholder
        self._pending: dict[int, int] = {}    # carries set by the open row, valid from the next row
        self._used: set[int] = set()

    def open_row(self) -> None:
        if self.rows:
            self._finish_row()
        self.rows.append([])
        self._current = None
        self._used = set()

    def open_cell(self, colspan: int = 1, rowspan: int = 1) -> None:
        if not self.rows:
            self.open_row()
        row = self.rows[-1]
        while self._carry.get(len(row), 0) > 0 and len(row) not in self._used:
            self._used.add(len(row))
            self._carry[len(row)] -= 1
            row.append([])
        column = len(row)
        self._current = []
        row.append(self._current)
        colspan = max(1, min(colspan, self.MAX_SPAN))
        row.extend([] for _ in range(colspan - 1))
        if rowspan > 1:
            for c in range(column, column + colspan):
                self._pending[c] = min(rowspan, self.MAX_SPAN) - 1

    def _finish_row(self) -> None:
        row = self.rows[-1]
        for column in sorted(self._carry):
            if self._carry[column] > 0 and column not in self._used:
                while len(row) <= column:
                    row.append([])
                self._carry[column] -= 1
        self._carry = {c: v for c, v in self._carry.items() if v > 0}
        for column, value in self._pending.items():
            self._carry[column] = max(self._carry.get(column, 0), value)
        self._pending = {}

    @property
    def lines(self) -> list[str]:
        """where the text goes now: the open cell, else the stray text"""
        return self._current if self._current is not None else self.stray

    @property
    def columns(self) -> int:
        return max((len(row) for row in self.rows), default=0)
