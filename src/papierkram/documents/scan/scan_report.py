"""What a 'scan lauf' did (or, as a preview, would do): the feeds taken (new, already in the cache,
duplicates, blocked with reason), what left the inbox, the page accounting of the whole cache per final class
(PageRecord.kind), read/unread, the cost of this run (from the ledger: total after minus total before),
the results of the stages (each stage may put its own report under its name: .lines() / .to_dict()),
the stages that are not built yet, and why the run stopped. Once a plan exists (stage 'ordnen'), the page
balance comes from GROUP's PageAccounting summary (documents, empty, privacy, separators, duplicates, missing
pages, unclear, open chunk, removed by Gunnar) - never recounted here; the cost per stage from the ledger lines
of this run. A document Gunnar took out of the archive is not counted as filed.
direct_cost: what this run paid directly (its ledger lines without the batch mark) - the budget's measure
(ScanRunContext.budget_left); answers fetched from a batch were counted when they were submitted. The cost line
names the part booked from batches ('davon über Batch'); the section 'batch' (ScanBatch) comes in through
stage_reports. The preview names both prices (immediate and through --batch, ScanPreview). rounds: with --warten
the stage reports of every earlier round (ScanRun.new_round) - shown before the last round's, none is lost.
lines(): plain German; to_dict(): the same as JSON."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from ..intake.cost_estimate import CostEstimate
from .feed_record import FeedRecord
from .grouping.page_accounting import PageAccounting
from .grouping.scan_plan import ScanPlan
from .feed_source import FeedSource
from .scan_store import ScanStore


class ScanReport:
    def __init__(self, store: ScanStore, dry_run: bool = False, separator_side: str = "danach"):
        self.store = store
        self.dry_run = dry_run
        self.separator_side = separator_side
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
        self.rounds: list[dict[str, object]] = []      # --warten: the stage reports of the earlier rounds
        self.stopped: str | None = None                 # why the run stopped early
        self.stopped_in: str | None = None              # the stage that stopped it
        self.skipped: list[str] = []                    # paid stages left out after a budget stop
        self.failed = False                             # a stop that is an error (exit code 1)
        self.cost_before = store.ledger.total()
        self._ledger_start = len(store.ledger.entries())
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

    def _run_entries(self) -> list[dict]:
        """the ledger lines of this run"""
        return self.store.ledger.entries()[self._ledger_start:]

    @property
    def direct_cost(self) -> Decimal:
        """USD this run paid directly (its ledger lines without the batch mark)"""
        return self.store.ledger.direct_total(self._run_entries())

    @property
    def batch_cost(self) -> tuple[int, Decimal]:
        """(calls, USD) of this run's ledger lines booked from batches"""
        return self.store.ledger.batch_total(self._run_entries())

    def stage_costs(self) -> dict[str, Decimal]:
        """USD per ledger stage (pruefen, lesen, klaeren, ordnen, ordnen_klaeren, kopf) of this run's calls"""
        costs: dict[str, Decimal] = {}
        for entry in self._run_entries():
            stage = str(entry.get("stufe", ""))
            costs[stage] = costs.get(stage, Decimal(0)) + self.store.ledger.usd_of(entry)
        return costs

    def plan(self) -> ScanPlan | None:
        """the grouping's plan, None before the first 'ordnen'"""
        file = self.store.paths.plan_file
        return ScanPlan.load(file) if file.exists() else None

    def accounting(self, plan: ScanPlan | None) -> PageAccounting | None:
        """GROUP's PageAccounting of the whole cache under plan (None without a plan)"""
        if plan is None:
            return None
        return PageAccounting.of_store(self.store, plan, self.separator_side)

    @staticmethod
    def filed(plan: ScanPlan | None, accounting: PageAccounting | None) -> int:
        """documents of the plan in the archive (filed with a path, not taken out by Gunnar since)"""
        removed = accounting.removed if accounting is not None else {}
        return sum(1 for d in plan.documents if d.filing is not None and d.filing.path
                   and d.nr not in removed) if plan else 0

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
        lines.append(f"  Im Cache jetzt: {len(self.store.feeds())} PDFs (Stapel), {total} Seiten, davon gelesen {read}.")
        plan = self.plan()
        accounting = self.accounting(plan)
        if accounting is None:
            if kinds:
                lines.append("  Seiten je Klasse: " + ", ".join(f"{k} {n}" for k, n in sorted(kinds.items())))
        else:
            s = accounting.summary()
            check = "jede Seite genau einmal" if s.balanced else "STIMMT NICHT - siehe Prüfseite"
            lines.append(f"  Seitenbilanz: {s.pages} Seiten = {s.terms()} ({check})")
            filed = self.filed(plan, accounting)
            lines.append(f"  Dokumente: {s.documents}, davon im Archiv abgelegt {filed}; Bereich "
                         f"noch offen (Trennzettel nicht gescannt): {s.open_documents}; fehlende Seiten: "
                         f"{s.missing_pages}" + (f"; Planfehler: {s.problems}" if s.problems else ""))
            if s.removed_documents:
                lines.append(f"  von Gunnar aus dem Archiv entfernt: {s.removed_documents} Dokument(e) mit "
                             f"{s.removed_pages} Seite(n) - kein Fehler; zurück mit 'papierkram dokumente entfernen "
                             "--wiederzulassen <id>', der nächste 'scan lauf' legt sie ohne Aufruf wieder ab")
        for number, reports in enumerate(self.rounds, 1):
            lines.append(f"  Runde {number} (vor dem Warten auf den Batch):")
            lines += [f"    {line}" for line in self._report_lines(reports)]
        if self.rounds:
            lines.append(f"  Runde {len(self.rounds) + 1}:")
        lines += [f"  {line}" for line in self._report_lines(self.stage_reports)]
        costs = self.stage_costs()
        per_stage = ", ".join(f"{k} {usd(v)}" for k, v in costs.items()) or "keine Aufrufe"
        calls, batch_usd = self.batch_cost
        from_batch = f"; davon über Batch {calls} Aufruf(e), {usd(batch_usd)}" if calls else ""
        lines.append(f"  Kosten dieses Laufs: {usd(self.cost)} ({per_stage}{from_batch}); alle Scan-Läufe "
                     f"zusammen {usd(self.store.ledger.total())} (scan/kosten.jsonl)")
        lines += self._source_lines()
        if self.store.paths.review_file.exists() and "pruefseite" not in self.stage_reports:
            lines.append(f"  Prüfseite: {self.store.paths.review_file}")
        lines.append(f"  Rohstapel: {self.store.paths.raw}")
        lines.append(f"  Seiten-Cache: {self.store.paths.pages}")
        if self.stopped:
            lines.append(f"  Angehalten: {self.stopped}")
            if self.skipped:
                lines.append(f"  Ausgelassen (der nächste Lauf macht sie): {', '.join(self.skipped)}")
        if self.not_built:
            lines.append(f"  Noch nicht gebaut: {', '.join(self.not_built)} - diese Schritte hat der Lauf nicht "
                         "gemacht.")
        return lines

    @staticmethod
    def _report_lines(reports: dict[str, object]) -> list[str]:
        lines = []
        for report in reports.values():
            sub = getattr(report, "lines", None)
            if callable(sub):
                lines += sub()
        return lines

    @staticmethod
    def _report_dicts(reports: dict[str, object]) -> dict:
        data = {}
        for name, report in reports.items():
            sub = getattr(report, "to_dict", None)
            if callable(sub):
                data[name] = sub()
        return data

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
            lines.append(f"  Kostenschätzung Lesen: {p['schaetzung']}")
        for line in p.get("schaetzung_weiter", []):
            lines.append(f"  Kostenschätzung {line}")
        if p.get("schaetzung_gesamt_usd") is not None:
            lines.append(f"  Kostenschätzung zusammen: {usd(Decimal(p['schaetzung_gesamt_usd']))}")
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
                "kosten_batch_usd": str(self.batch_cost[1]),
                "entfernt": self.removed, "bleiben": [{"datei": a, "grund": b} for a, b in self.stays],
                "keine_stapel": [{"datei": a, "grund": b} for a, b in self.not_feeds],
                "andere_dateien": self.other_files, "hinweise": self.notes,
                "schritte": self.stages_done, "ausgelassen": self.skipped, "angehalten_in": self.stopped_in, "nicht_gebaut": self.not_built, "angehalten": self.stopped,
                "roh": str(self.store.paths.raw), "seiten_cache": str(self.store.paths.pages),
                "kosten_je_schritt": {k: str(v) for k, v in self.stage_costs().items()},
                "pruefseite": str(self.store.paths.review_file) if self.store.paths.review_file.exists() else None}
        if self.preview is None:
            plan = self.plan()
            accounting = self.accounting(plan)
            summary = accounting.summary() if accounting is not None else None
            data["bilanz"] = dict(summary.to_dict(), ausgeglichen=summary.balanced) if summary else None
            data["abgelegt"] = self.filed(plan, accounting)
            data["von_gunnar_entfernt"] = ([{"dokument": f"D{nr}", "grund": why}
                                           for nr, why in sorted(accounting.removed.items())] if accounting else [])
        data.update(self._report_dicts(self.stage_reports))
        if self.rounds:
            data["runden_vorher"] = [self._report_dicts(reports) for reports in self.rounds]
        if self.preview is not None:
            data["vorschau_daten"] = self.preview
        return data
