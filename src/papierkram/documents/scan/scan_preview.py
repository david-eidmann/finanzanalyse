"""The dry run of 'scan lauf': the collected feeds looked at straight from their source files - nothing copied,
nothing written, nothing sent. A feed already in the cache is taken from its records; any other is hashed
(PageHasher) and analysed locally (LocalAnalysis) - a page already in the cache (same hash) counts as read.
Fills report.preview: feeds, pages, pages per local class, separators found ('<feed>' S.<page>), pages read in
the cache, the cost estimates: the reading (AI's ReadingEstimate over the pages that would be sent; a blocked
feed sends nothing), the grouping (GroupingCostEstimate.USD_PER_PAGE over the pages not yet in a planned
document) and the header calls (documents are unknown before the grouping: estimated from those pages with
GroupingCostEstimate.PAGES_PER_DOCUMENT, each priced by the intake's CostEstimate.header at the header model),
and the filed documents whose header the next run makes anew because it was built locally for the private name
list ([pseudonym] familiengespraeche_zur_api on) or whose transcript changed since its header was made (a settled
tie-break) - HeaderStage.filed_catch_up, priced by their transcripts; tie-breaks this run makes are not in it.
Cached pages of feeds not collected this time that wait for a tie-break (--gruendlich) are counted too - a real
run makes it over the whole cache.
Both prices: the lines above are the immediate run; one more line and preview['batch'] give the price through
--batch - the reading from best (cache hits as in an immediate run) to worst (none: ReadingEstimate's batch
estimate), the grouping and the headers (and their catch-up) at half price (--batch is one switch for every paid
stage, Gunnar 2026-12-05); gesamt_usd_von / gesamt_usd_bis add them up; runden names the honest number of rounds
(ROUNDS: reading 2-3, grouping one window per pile part a round, headers 1 - typically 5-10)."""
from __future__ import annotations

import logging
from collections import Counter
from decimal import Decimal

from .scan_report import ScanReport
from .scan_run_context import ScanRunContext

log = logging.getLogger("papierkram.documents.scan")


class ScanPreview:
    CENT = Decimal("0.01")
    ROUNDS = "5-10"         # --batch: rounds of a whole run (reading 2-3, grouping one window per pile part, headers 1)

    def __init__(self, run: ScanRunContext, analyser=None, hasher=None):
        self.rc = run
        self._analyser = analyser
        self._hasher = hasher

    def fill(self, report: ScanReport) -> None:
        store = self.rc.store
        kinds, separators, read, known, pages = Counter(), [], 0, 0, 0
        to_send = []            # (LocalFindings, cached PageRecord | None) of the pages a real run may send
        to_group = 0            # pages of open feeds that are in no planned document yet (and not surely empty)
        plan = report.plan()
        planned = {h for d in plan.documents for h in d.pages} if plan is not None else set()
        firsts = [s for s in self.rc.sources if not s.duplicate_of]
        new = [s.path for s in firsts if store.feed_by_sha(s.sha256) is None]
        many = getattr(self.analyser, "analyse_many", None)
        analysed = many(new) if many is not None and new else {}
        for n, source in enumerate(firsts, 1):
            feed = store.feed_by_sha(source.sha256)
            if feed is not None:
                known += 1
                hashes = list(feed.pages)
                records = [store.page(h) for h in hashes]
                findings = [r.local for r in records]
            else:
                hashes = self.hasher.hashes(source.path)
                findings = analysed.get(source.path) or self.analyser.analyse(source.path)
                records = [store.page(h) for h in hashes]
            self.rc.say(f"[{n}/{len(firsts)}] angesehen {source.shown} ({len(findings)} Seiten)")
            for number, (page_hash, local, record) in enumerate(zip(hashes, findings, records), 1):
                pages += 1
                kinds[local.kind] += 1
                if local.kind == local.TRENNER:
                    separators.append(f"{source.shown} S.{number}")
                if record is not None and record.read:
                    read += 1
                if not source.blocked:
                    to_send.append((local, record))
                    if page_hash not in planned and local.kind not in (local.LEER_SICHER, local.TRENNER):
                        to_group += 1
        to_send += self._tie_breaks_elsewhere({r.hash for _, r in to_send if r is not None})
        report.preview = {"stapel": len(firsts), "seiten": pages, "klassen": dict(kinds), "trenner": separators,
                          "gelesen": read, "bekannt": known, "zu_senden": len(to_send),
                          **self._estimate(to_send)}
        report.preview.update(self._later(to_group, report.preview.get("schaetzung_usd")))
        self._batch_prices(report.preview)

    def _later(self, pages: int, reading_usd: str | None) -> dict:
        """the estimate of 'ordnen' and 'kopf' for pages not yet grouped (the stages after them cost nothing)"""
        from ..intake.cost_estimate import CostEstimate
        from .filing.header_stage import HeaderStage
        from .grouping.grouping_cost_estimate import GroupingCostEstimate
        g = GroupingCostEstimate
        grouping = (g.USD_PER_PAGE * pages).quantize(Decimal("0.01"))
        documents = int((Decimal(pages) / g.PAGES_PER_DOCUMENT).to_integral_value()) if pages else 0
        model = HeaderStage(self.rc).model()
        one = CostEstimate(model).header(int(g.PAGES_PER_DOCUMENT * g.CHARS_PER_PAGE)) or Decimal(0)
        headers = (one * documents).quantize(Decimal("0.01"))
        catch_up = self._catch_up(model)
        private = [e for _, reason, e in catch_up if reason == HeaderStage.PRIVATE]
        changed = [e for _, reason, e in catch_up if reason == HeaderStage.CHANGED]
        catch_up_usd = sum(private, Decimal(0)).quantize(Decimal("0.01"))
        changed_usd = sum(changed, Decimal(0)).quantize(Decimal("0.01"))
        total = grouping + headers + catch_up_usd + changed_usd + (Decimal(reading_usd) if reading_usd else Decimal(0))
        lines = [f"Ordnen: {pages} Seiten noch in keinem Dokument, je ~{g.USD_PER_PAGE} USD = {grouping} USD",
                 f"Köpfe: Dokumente sind vor dem Ordnen unbekannt - aus den Seiten geschätzt ~{documents} "
                 f"(~{g.PAGES_PER_DOCUMENT} Seiten je Dokument), je ~{one.quantize(Decimal('0.001'))} USD "
                 f"({model}) = {headers} USD"]
        if private:
            lines.append(f"Köpfe nachholen: {len(private)} abgelegte Dokumente mit lokal erstelltem Kopf wegen der "
                         f"privaten Namensliste bekommen den Kopf-Aufruf (pseudonymisiert, [pseudonym] "
                         f"familiengespraeche_zur_api) = {catch_up_usd} USD ({model})")
        if changed:
            lines.append(f"Köpfe erneuern: {len(changed)} abgelegte Dokumente, deren Abschrift sich geändert hat "
                         f"(Drittlesung), bekommen einen neuen Kopf, die Begleitdatei Abschrift und Kopf = "
                         f"{changed_usd} USD ({model})")
        return {"ordnen_seiten": pages, "ordnen_usd": str(grouping), "dokumente_geschaetzt": documents,
                "koepfe_usd": str(headers), "kopf_modell": model, "koepfe_nachholen": len(catch_up),
                "koepfe_nachholen_usd": str(catch_up_usd), "koepfe_erneuern": len(changed),
                "koepfe_erneuern_usd": str(changed_usd), "schaetzung_gesamt_usd": str(total),
                "schaetzung_weiter": lines}

    def _batch_prices(self, preview: dict) -> None:
        """preview['batch'] completed and its line added to schaetzung_weiter (see above)"""
        from ..transcription.model_pricing import ModelPricing
        half = ModelPricing.BATCH_FACTOR
        batch = preview.setdefault("batch", {"lesen_usd_von": "0", "lesen_usd_bis": "0"})
        grouping = Decimal(preview["ordnen_usd"])
        grouping_batch = (grouping * half).quantize(self.CENT)
        headers = ((Decimal(preview["koepfe_usd"]) + Decimal(preview["koepfe_nachholen_usd"])
                    + Decimal(preview["koepfe_erneuern_usd"])) * half).quantize(self.CENT)
        low, high = Decimal(batch["lesen_usd_von"]), Decimal(batch["lesen_usd_bis"])
        batch.update({"ordnen_usd": str(grouping), "ordnen_batch_usd": str(grouping_batch),
                      "koepfe_usd": str(headers), "gesamt_usd_von": str(low + grouping_batch + headers),
                      "gesamt_usd_bis": str(high + grouping_batch + headers), "runden": self.ROUNDS})
        preview["schaetzung_weiter"].append(
            f"über Batch (--batch): Lesen {low} bis {high} USD (ohne Cache-Treffer der höhere Wert), "
            f"Ordnen {grouping_batch} USD, Köpfe {headers} USD - zusammen {low + grouping_batch + headers} bis "
            f"{high + grouping_batch + headers} USD; dafür in Runden (je bis zu 24 h, meist unter 1 h): Lesen 2-3, "
            f"Ordnen je Stapelteil ein Fenster pro Runde, Köpfe 1 - typisch {self.ROUNDS} Runden")

    def _catch_up(self, model: str) -> list:
        """(document, reason, estimate) of the filed documents whose header the next run makes anew"""
        from .filing.header_stage import HeaderStage
        from .filing.plan_view import PlanView
        if not self.rc.store.paths.plan_file.is_file():
            return []
        return HeaderStage(self.rc).filed_catch_up(PlanView(self.rc.store, self.rc.settings.separator_side), model)

    def _tie_breaks_elsewhere(self, known: set) -> list:
        """(local, record) of cached pages outside the collected feeds that a thorough run would tie-break"""
        if not self.rc.options.thorough:
            return []
        from .ai.reading_policy import ReadingPolicy
        settings = self.rc.settings
        policy = ReadingPolicy(settings.read_model, settings.clarify_model, thorough=True)
        found = []
        for place in self.rc.store.places():
            record = place.record
            store = self.rc.store
            if record.hash in known or any(store.feed_by_sha(sha) is None or store.feed_by_sha(sha).blocked
                                           for sha, _ in record.occurrences):
                continue
            known.add(record.hash)
            if policy.next_step(record, blocked=False) == "drittlesen":
                found.append((record.local, record))
        return found

    def _estimate(self, to_send: list) -> dict:
        try:
            from .ai.reading_estimate import ReadingEstimate
        except ModuleNotFoundError:
            return {"schaetzung": "noch nicht gebaut (ReadingEstimate fehlt)", "schaetzung_usd": None}
        estimate = ReadingEstimate(self.rc.settings, thorough=self.rc.options.thorough).of(to_send)
        return {"schaetzung": estimate.text(), "schaetzung_usd": str(estimate.usd),
                "batch": {"lesen_usd_von": str(estimate.batch_usd.quantize(self.CENT)),
                          "lesen_usd_bis": str(estimate.batch_usd_worst.quantize(self.CENT))}}

    @property
    def analyser(self):
        if self._analyser is None:
            from .local.local_analysis import LocalAnalysis
            self._analyser = LocalAnalysis()
        return self._analyser

    @property
    def hasher(self):
        if self._hasher is None:
            from .local.page_hasher import PageHasher
            self._hasher = PageHasher()
        return self._hasher
