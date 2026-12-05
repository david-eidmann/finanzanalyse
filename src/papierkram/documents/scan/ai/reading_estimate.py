"""The cost estimate of the paid page stages - for the dry run (of) and for the budget of a run (per_call).

Per call: measured token counts (2026-12-02, PagePrompt v2, image long edge 2200 px, see TOKENS) priced with
ModelCatalog at the stage's model. Once calls of the run are measured (observe), the mean observed USD of that stage and model replaces the constant.
The dry run assumes what the pilots saw: a probably empty page is read after its check in SHARE_CHECK_READ of
the cases (all with --gruendlich), and SHARE_SECOND of the read pages get a second reading; with --gruendlich
SHARE_THIRD of the second readings dispute numbers and get a tie-break (real run 2026-12-02: 43 of 180). A page
whose two readings are cached and dispute numbers counts as one tie-break.

Batch price (--batch, documents/batch): every token at half price, but a cache hit is only 'best effort' there.
per_call counts the cached system text (CACHED_TOKENS of the stage) as a cache read; per_call_batch(...,
worst=False) is half of it (hits as in an immediate run), worst=True half of it with those tokens written to the
cache instead of read: 0.5 x (per_call + CACHED_TOKENS x (cache-write price - cache-read price)). The budget of a
batch run counts the worst case; of() also sets batch_usd (best) and batch_usd_worst for the dry run."""
from __future__ import annotations

import threading
from decimal import Decimal

from ...transcription.model_catalog import ModelCatalog
from ...transcription.model_pricing import ModelPricing
from .reading_policy import ReadingPolicy

TOKENS = {                      # stage -> (input, output) tokens per call, measured 2026-12-02 on real pages
    # input as the uncached equivalent: ~10.5k tokens per reading, of which the ~6.1k system text is a cache read
    # once the run is warm; check ~5.3k with ~0.9k cached. Measured USD per page: haiku check 0.0003, opus
    # reading of a blank page 0.025, of a content page 0.052 (low) / 0.058 (medium) / 0.065 (high); verification reading: see klaeren
    "pruefen": (2_000, 200),
    "lesen": (6_000, 2_000),
    "lesen_leer": (5_000, 250),
    "klaeren": (6_000, 3_000),        # opus xhigh verification (VerifyPrompt)
    # tie-break (TieBreakPrompt): not measured yet - two bands of ~3.5 MP (~4.7k tokens each) and ~1.5k text in,
    # a short answer but long thinking at effort max out (assumed)
    "drittlesen": (11_000, 8_000),
}


class ReadingEstimate:
    # stage -> tokens of the static system text that per_call counts as a cache read (lesen ~6.1k measured, the
    # check ~0.9k measured; klaeren and drittlesen assumed)
    CACHED_TOKENS = {"pruefen": 900, "lesen": 6_100, "lesen_leer": 6_100, "klaeren": 6_100, "drittlesen": 1_500}
    SHARE_CHECK_READ = Decimal("0.4")
    SHARE_SECOND = Decimal("0.15")
    SHARE_THIRD = Decimal("0.25")
    MIN_OBSERVED = 3

    def __init__(self, settings, thorough: bool = False, read_model: str | None = None):
        self.check_model = settings.check_model
        self.read_model = read_model or settings.read_model
        self.clarify_model = settings.clarify_model
        self.thorough = thorough
        self._observed: dict[tuple[str, str], list[Decimal]] = {}
        self._lock = threading.Lock()
        self.usd = Decimal(0)
        self.batch_usd = Decimal(0)
        self.batch_usd_worst = Decimal(0)
        self.counts: dict[str, Decimal] = {}

    # --- per call (budget) -------------------------------------------------------------------------
    def per_call(self, stage: str, model: str, empty: bool = False) -> Decimal:
        with self._lock:
            seen = self._observed.get((stage, model), [])
            if len(seen) >= self.MIN_OBSERVED:
                return sum(seen, Decimal(0)) / len(seen)
        key = "lesen_leer" if stage == "lesen" and empty else stage
        tokens_in, tokens_out = TOKENS[key]
        cost = ModelCatalog.cost(model, tokens_in, tokens_out)
        if cost is None:
            raise ValueError(f"Modell {model!r} ohne bekannten Preis")
        return cost

    def per_call_batch(self, stage: str, model: str, empty: bool = False, worst: bool = True) -> Decimal:
        """the estimate of one call through the Message Batches API (see above); worst: no cache hit"""
        half = self.per_call(stage, model, empty) * ModelPricing.BATCH_FACTOR       # per_call checked the price
        if not worst:
            return half
        cached = self.CACHED_TOKENS["lesen_leer" if stage == "lesen" and empty else stage]
        write = ModelCatalog.cost(model, cached, 0, cache_write_tokens=cached, batch=True)
        read = ModelCatalog.cost(model, cached, 0, cache_read_tokens=cached, batch=True)
        return half + (write - read)

    def observe(self, stage: str, model: str, usd: Decimal) -> None:
        with self._lock:
            self._observed.setdefault((stage, model), []).append(usd)

    # --- dry run (SPINE's ScanPreview) ---------------------------------------------------------------
    def of(self, pages) -> "ReadingEstimate":
        """pages: [(LocalFindings, PageRecord|None)] that a real run might send (blocked feeds left out). A page
        with a current reading costs nothing. Sets .usd and .counts (expected calls per stage)."""
        policy = ReadingPolicy(self.read_model, self.clarify_model, self.thorough)
        counts = {"pruefen": Decimal(0), "lesen": Decimal(0), "lesen_leer": Decimal(0), "klaeren": Decimal(0),
                  "drittlesen": Decimal(0)}
        third = self.SHARE_THIRD if self.thorough and self.clarify_model else Decimal(0)
        for local, record in pages:
            if record is not None:
                step = policy.next_step(record, blocked=False)
                if step is None:
                    continue
                if step == "klaeren":
                    counts["klaeren"] += 1
                    counts["drittlesen"] += third
                    continue
                if step == "drittlesen":
                    counts["drittlesen"] += 1
                    continue
            if local.kind == "leer_sicher":
                continue
            if ReadingPolicy.probably_empty(local):
                if record is None or record.check is None:
                    counts["pruefen"] += 1
                counts["lesen_leer"] += 1 if self.thorough else self.SHARE_CHECK_READ
            else:
                counts["lesen"] += 1
                counts["klaeren"] += self.SHARE_SECOND if self.clarify_model else 0
                counts["drittlesen"] += self.SHARE_SECOND * third
        models = {"pruefen": self.check_model, "lesen": self.read_model, "lesen_leer": self.read_model,
                  "klaeren": self.clarify_model, "drittlesen": self.clarify_model}
        self.counts = counts
        calls = [("lesen" if k == "lesen_leer" else k, models[k], k == "lesen_leer", n) for k, n in counts.items() if n]
        self.usd = sum((n * self.per_call(stage, model, empty=empty) for stage, model, empty, n in calls), Decimal(0))
        self.batch_usd = sum((n * self.per_call_batch(stage, model, empty, worst=False)
                              for stage, model, empty, n in calls), Decimal(0))
        self.batch_usd_worst = sum((n * self.per_call_batch(stage, model, empty)
                                    for stage, model, empty, n in calls), Decimal(0))
        return self

    def text(self) -> str:
        c = self.counts
        q = Decimal("0.01")
        return (f"geschätzt {self.usd.quantize(q)} USD: {int(c.get('pruefen', 0))} Prüfungen ({self.check_model}), "
                f"~{int(c.get('lesen', 0) + c.get('lesen_leer', 0))} Lesungen ({self.read_model}), "
                f"~{int(c.get('klaeren', 0))} Zweitlesungen ({self.clarify_model})"
                + (f", ~{int(c.get('drittlesen', 0))} Drittlesungen ({self.clarify_model})"
                   if c.get("drittlesen") else "")
                + (", gründlich" if self.thorough else ""))
