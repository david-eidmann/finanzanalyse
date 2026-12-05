"""'papierkram scan stand': the page accounting so far, from the cache only (no API, nothing written):
feeds (blocked ones named), pages per final class (PageRecord.kind), read / still to read (pages of blocked
feeds are never read), the tie-breaks of disputed numbers (settled / open / still to do, AI's PageVerdict),
cost per stage and model from the ledger (the tie-break as stage 'drittlesen').

Further sections (the grouping's accounting, the batches of 'scan lauf --batch', the review page) hook in through SECTIONS: 'module:Class', built
as Class(store) when its module exists, with .lines() and .to_dict() - one more line there, nothing else."""
from __future__ import annotations

import importlib
from collections import Counter

from ..intake.cost_estimate import CostEstimate
from .ai.page_verdict import PageVerdict
from .scan_store import ScanStore


class ScanStatus:
    SECTIONS: tuple[tuple[str, str], ...] = (
        ("ordnung", "papierkram.documents.scan.grouping.grouping_status:GroupingStatus"),
        ("batch", "papierkram.documents.scan.scan_batch_status:ScanBatchStatus"),     # open batches, offline
        ("pruefseite", "papierkram.documents.scan.review.review_section:ReviewSection"),   # rewrites pruefung.html
    )

    def __init__(self, store: ScanStore):
        self.store = store
        self.feeds = store.feeds()
        blocked = {f.sha256 for f in self.feeds if f.blocked}
        self.kinds: Counter = Counter()
        self.read = self.unread = self.blocked_pages = 0
        self.tie_breaks: Counter = Counter()     # geklaert / offen / ausstehend (pages with disputed numbers)
        seen = set()
        for place in store.places():
            if place.record.hash not in seen and place.feed.sha256 not in blocked:
                seen.add(place.record.hash)
                self._count_tie_break(place.record)
            self.kinds[place.record.kind] += 1
            if place.feed.sha256 in blocked:
                self.blocked_pages += 1
            elif place.record.read:
                self.read += 1
            else:
                self.unread += 1
        self.pages = sum(self.kinds.values())
        self.distinct = len({h for f in self.feeds for h in f.pages})
        self.costs = store.ledger.totals()
        self.sections = self._sections()

    def _count_tie_break(self, record) -> None:
        if not PageVerdict.disputes(record):
            return
        if PageVerdict.tie_break(record) is None:
            self.tie_breaks["ausstehend"] += 1
        else:
            self.tie_breaks["geklaert" if PageVerdict.settled(record) else "offen"] += 1

    def _sections(self) -> dict[str, object]:
        result = {}
        for name, target in self.SECTIONS:
            module_name, _, class_name = target.partition(":")
            try:
                module = importlib.import_module(module_name)
            except ModuleNotFoundError as e:
                if e.name and (module_name == e.name or module_name.startswith(e.name + ".")):
                    continue
                raise
            cls = getattr(module, class_name, None)
            if cls is not None:
                result[name] = cls(self.store)
        return result

    def lines(self) -> list[str]:
        usd = CostEstimate.text
        if not self.feeds:
            return [f"Gunnar, im Scan-Cache ({self.store.paths.root}) liegt noch kein Stapel - "
                    "'papierkram scan lauf --dry-run' zeigt, was im Eingang liegt."]
        lines = [f"Gunnar, Scan-Cache: {len(self.feeds)} Stapel, {self.pages} Seiten ({self.distinct} verschiedene).",
                 f"  gelesen: {self.read}, noch zu lesen: {self.unread}, gesperrt (nie an die API): {self.blocked_pages}"]
        if "ordnung" not in self.sections:      # with a plan the balance below is the one page count
            lines.insert(1, "  Seiten je Klasse (Lesung): " + ", ".join(f"{k} {n}" for k, n in sorted(self.kinds.items())))
        if self.tie_breaks:
            t = self.tie_breaks
            lines.append(f"  Zahlen strittig zwischen Lesung und Prüflesung: {sum(t.values())} Seiten - per Drittlesung "
                         f"geklärt {t['geklaert']}, offen (unleserlich) {t['offen']}, Drittlesung ausstehend "
                         f"{t['ausstehend']} (scan lauf --gruendlich)")
        blocked = [f for f in self.feeds if f.blocked]
        if blocked:
            lines.append(f"  gesperrte Stapel ({len(blocked)}):")
            lines += [f"    {f.nr} {f.name} - {f.blocked}" for f in blocked]
        if self.costs:
            lines.append(f"  Kosten bisher: {usd(self.store.ledger.total())}")
            lines += [f"    {stage} {model}: {calls} Aufruf(e), {usd(cost)}"
                      for (stage, model), (calls, cost) in sorted(self.costs.items())]
        for section in self.sections.values():
            lines += [f"  {line}" for line in section.lines()]
        lines.append(f"  Rohstapel: {self.store.paths.raw}; Seiten-Cache: {self.store.paths.pages}")
        return lines

    def to_dict(self) -> dict:
        data = {"stapel": [{"nr": f.nr, "name": f.name, "datei": f.file, "gescannt": f.scanned,
                            "seiten": f.page_count, "gesperrt": f.blocked or None} for f in self.feeds],
                "seiten": self.pages, "verschiedene_seiten": self.distinct, "klassen": dict(self.kinds),
                "gelesen": self.read, "ungelesen": self.unread, "gesperrte_seiten": self.blocked_pages,
                "drittlesung": dict(self.tie_breaks),
                "kosten_usd": str(self.store.ledger.total()),
                "kosten": [{"stufe": s, "modell": m, "aufrufe": c, "usd": str(u)}
                           for (s, m), (c, u) in sorted(self.costs.items())],
                "roh": str(self.store.paths.raw), "seiten_cache": str(self.store.paths.pages)}
        for name, section in self.sections.items():
            data[name] = section.to_dict()
        return data
