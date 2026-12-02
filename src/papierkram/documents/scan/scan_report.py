"""What a 'scan lauf' did (or, as a preview, would do): the feeds taken (new, already in the cache,
duplicates, blocked with reason), what left the inbox, the page accounting of the whole cache per final class
(PageRecord.kind), read/unread, the cost of this run (from the ledger: total after minus total before),
the results of the stages (each stage may put its own report under its name: .lines() / .to_dict()),
the stages that are not built yet, and why the run stopped. lines(): plain German; to_dict(): the same as JSON."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from ..intake.cost_estimate import CostEstimate
from .feed_record import FeedRecord
from .feed_source import FeedSource
from .scan_store import ScanStore


class ScanReport:
    def __init__(self, store: ScanStore, dry_run: bool = False):
        self.store = store
        self.dry_run = dry_run
        self.sources: list[FeedSource] = []
        self.feeds: dict[str, FeedRecord] = {}          # sha -> record of every feed of this run (ingested)
        self.new: list[str] = []                        # sha of the feeds ingested now
        self.removed: list[str] = []                    # shown names that left the inbox
        self.stays: list[tuple[str, str]] = []          # (shown, why) of inbox files that stay against the plan
        self.not_feeds: list[tuple[str, str]] = []
        self.other_files = 0
        self.notes: list[str] = []
        self.stages_done: list[str] = []
        self.not_built: list[str] = []
        self.stage_reports: dict[str, object] = {}
        self.stopped: str | None = None                 # why the run stopped early
        self.failed = False                             # a stop that is an error (exit code 1)
        self.cost_before = store.ledger.total()
        self.preview: dict | None = None                # the dry run's numbers (ScanPreview)

    # --- numbers -------------------------------------------------------------------------------------
    @property
    def duplicates(self) -> list[FeedSource]:
        return [s for s in self.sources if s.duplicate_of]

    @property
    def blocked(self) -> list[FeedSource]:
        return [s for s in self.sources if s.blocked and not s.duplicate_of]

    def page_counts(self) -> tuple[int, Counter, int]:
        """(pages of every feed in the cache, per final class, of them read) - a page in two feeds counts twice;
        the stages work on the whole cache, so a run that only continues reads shows the whole state"""
        kinds, read, total = Counter(), 0, 0
        for feed in self.store.feeds():
            for page_hash in feed.pages:
                record = self.store.page(page_hash)
                total += 1
                if record is None:
                    kinds["fehlt"] += 1
                    continue
                kinds[record.kind] += 1
                read += record.read
        return total, kinds, read

    @property
    def cost(self) -> Decimal:
        return self.store.ledger.total() - self.cost_before

    @property
    def ok(self) -> bool:
        return not self.failed and not self.stays

    # --- text ----------------------------------------------------------------------------------------
    def lines(self) -> list[str]:
        if self.preview is not None:
            return self._preview_lines()
        usd = CostEstimate.text
        lines = []
        total, kinds, read = self.page_counts()
        lines.append(f"Gunnar, Scan-Lauf: {len(self.feeds)} Stapel genommen ({len(self.new)} neu aufgenommen, "
                     f"{len(self.feeds) - len(self.new)} schon im Cache).")
        lines.append(f"  Im Cache jetzt: {len(self.store.feeds())} Stapel, {total} Seiten.")
        if kinds:
            lines.append("  Seiten je Klasse: " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
            lines.append(f"  gelesen: {read} von {total} Seiten")
        for name, report in self.stage_reports.items():
            sub = getattr(report, "lines", None)
            if callable(sub):
                lines += [f"  {line}" for line in sub()]
        lines.append(f"  Kostenbuch (scan/kosten.jsonl): dieser Lauf {usd(self.cost)}, alle Scan-Läufe zusammen "
                     f"{usd(self.store.ledger.total())}")
        lines += self._source_lines()
        lines.append(f"  Rohstapel: {self.store.paths.raw}")
        lines.append(f"  Seiten-Cache: {self.store.paths.pages}")
        if self.stopped:
            lines.append(f"  Angehalten: {self.stopped}")
        if self.not_built:
            lines.append(f"  Noch nicht gebaut: {', '.join(self.not_built)} - diese Schritte hat der Lauf nicht "
                         "gemacht; es ist noch nichts im Archiv abgelegt.")
        return lines

    def _source_lines(self) -> list[str]:
        lines = []
        if self.blocked:
            lines.append(f"  gesperrt, nie an die API ({len(self.blocked)}):")
            lines += [f"    {s.shown} - {s.blocked}" for s in self.blocked]
        if self.duplicates:
            lines.append(f"  doppelt (gleicher Inhalt, einmal aufgenommen) ({len(self.duplicates)}):")
            lines += [f"    {s.shown} = {s.duplicate_of}" for s in self.duplicates]
        if self.removed:
            lines.append(f"  aus dem Eingang genommen: {len(self.removed)} Datei(en) (Kopie geprüft in scan/roh/)")
        if self.stays:
            lines.append(f"  bleiben im Eingang ({len(self.stays)}):")
            lines += [f"    {shown} - {why}" for shown, why in self.stays]
        if self.not_feeds:
            lines.append(f"  kein Scan-Stapel, nicht genommen ({len(self.not_feeds)}):")
            lines += [f"    {shown} - {why}" for shown, why in self.not_feeds]
        if self.other_files:
            lines.append(f"  {self.other_files} andere Datei(en) im Ordner sind keine Scan-Stapel "
                         "(die sortiert 'papierkram eingang')")
        lines += [f"  Hinweis: {n}" for n in self.notes]
        return lines

    def _preview_lines(self) -> list[str]:
        p = self.preview
        usd = CostEstimate.text
        lines = [f"Gunnar, Vorschau (nichts kopiert, nichts gesendet): {p['stapel']} Stapel, {p['seiten']} Seiten."]
        lines.append("  Seiten je lokaler Klasse: " + ", ".join(f"{k} {n}" for k, n in sorted(p["klassen"].items())))
        if p["trenner"]:
            lines.append(f"  Trennblätter: {', '.join(p['trenner'])}")
        else:
            lines.append("  Trennblätter: keine gefunden")
        lines.append(f"  schon im Cache gelesen: {p['gelesen']} Seiten; schon aufgenommene Stapel: {p['bekannt']}")
        if p.get("schaetzung") is not None:
            lines.append(f"  Kostenschätzung: {p['schaetzung']}")
        elif p.get("schaetzung_usd") is not None:
            lines.append(f"  Kostenschätzung: {usd(Decimal(p['schaetzung_usd']))}")
        lines += self._source_lines()
        if self.not_built:
            lines.append(f"  Noch nicht gebaut: {', '.join(self.not_built)}")
        return lines

    def to_dict(self) -> dict:
        total, kinds, read = self.page_counts() if self.preview is None else (0, Counter(), 0)
        data = {"vorschau": self.dry_run,
                "stapel": [{"datei": s.shown, "sha256": s.sha256, "gesperrt": s.blocked or None,
                            "doppelt_von": s.duplicate_of or None,
                            "nr": self.feeds[s.sha256].nr if s.sha256 in self.feeds else None,
                            "neu": s.sha256 in self.new and not s.duplicate_of}
                           for s in self.sources],
                "seiten": total, "klassen": dict(kinds), "gelesen": read,
                "kosten_usd": str(self.cost), "kosten_gesamt_usd": str(self.store.ledger.total()),
                "entfernt": self.removed, "bleiben": [{"datei": a, "grund": b} for a, b in self.stays],
                "keine_stapel": [{"datei": a, "grund": b} for a, b in self.not_feeds],
                "andere_dateien": self.other_files, "hinweise": self.notes,
                "schritte": self.stages_done, "nicht_gebaut": self.not_built, "angehalten": self.stopped,
                "roh": str(self.store.paths.raw), "seiten_cache": str(self.store.paths.pages)}
        for name, report in self.stage_reports.items():
            sub = getattr(report, "to_dict", None)
            if callable(sub):
                data[name] = sub()
        if self.preview is not None:
            data["vorschau_daten"] = self.preview
        return data
