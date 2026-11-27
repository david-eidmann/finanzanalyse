"""Search hits as a fixed-width console table (German headings)."""
from __future__ import annotations

from .search_hit import SearchHit


class HitTable:
    COLUMNS = (("ID", 7), ("Datum", 10), ("Konto/Ordner", 22), ("Von", 28), ("Betreff", 52),
               ("Anh", 3), ("Finanz", 18))

    def lines(self, hits: list[SearchHit]) -> list[str]:
        out = [self._row([name for name, _ in self.COLUMNS]),
               self._row(["-" * width for _, width in self.COLUMNS])]
        for h in hits:
            sender = h.from_name or h.from_addr
            finance = f"{h.finance_class}/{h.finance_level}" if h.finance_class else ""
            if h.finance_signals:
                finance += f" !{h.finance_signals}"
            out.append(self._row([str(h.id), (h.date or "")[:10], f"{h.account}/{h.folder}", sender,
                                  ("[gelöscht] " if h.deleted else "") + h.subject,
                                  str(h.attachment_count or ""), finance]))
        return out

    def _row(self, values: list[str]) -> str:
        cells = []
        for value, (_, width) in zip(values, self.COLUMNS):
            value = " ".join(str(value).split())
            cells.append(value[: width - 1] + "…" if len(value) > width else value.ljust(width))
        return " ".join(cells).rstrip()
