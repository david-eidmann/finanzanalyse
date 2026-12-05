"""The batch switch of one 'scan lauf' (documents/batch on scan/batch.json and scan/batch/): which stages
submit to the Message Batches API, the gate each paid stage puts in front of its transcriber, fetching
(refresh), submitting what a stage queued, waiting (--warten), Gunnar's way out (discard) and the section
'Batch' of the run report and of 'scan stand'.

STAGES submit with --batch ('lesen', 'ordnen', 'kopf' - Gunnar 2026-12-05: one switch; ordering needs one round
per window of a pile, so a run takes typically 5-10 rounds). active: the run uses a gate at all - with --batch,
or while the book has open batches / direct marks / failures, or the inbox holds answers (an immediate run takes
what was fetched and never sends a subject that waits in a batch); found without the API. refresh() asks the API
only when the book has open entries - only then is the key needed - and writes the ledger line of every fetched
answer at once (batch price of its real tokens, "batch": true, batch_id and custom_id; idempotent - a stage never
books a fetched answer itself). full: the queued requests reached a part of a batch (MessageBatchApi.CHUNK_BYTES
or CHUNK_REQUESTS) - the stage submits early instead of holding every image. committed: the estimates (batch
price) of every entry this run created or left unclear, counted against --budget (ScanRunContext.budget_left).
settle(stage, asked): a stage that ended without a stop removes the fetched answers nobody needed (paid and booked)
- only of the ledger stages it could ask (a tie-break waits for the next --gruendlich run).
status_lines()/status_dict() read only the files (no API, no key)."""
from __future__ import annotations

import time
from decimal import Decimal
from typing import Callable

from ..batch.batch_book import BatchBook
from ..batch.batch_desk import BatchDesk
from ..batch.batch_entry import BatchEntry
from ..batch.batch_gate import BatchGate
from ..batch.batch_inbox import BatchInbox
from ..batch.batch_message import BatchMessage
from ..batch.batch_outcome import BatchOutcome
from ..batch.batch_refresh import BatchRefresh
from ..batch.batch_request import BatchRequest
from ..batch.message_batch_api import MessageBatchApi
from ..intake.cost_estimate import CostEstimate
from ..transcription.transcription_usage import TranscriptionUsage
from .ai.usage_record import UsageRecord
from .scan_ledger import ScanLedger


class ScanBatch:
    STAGES = ("lesen", "ordnen", "kopf")
    POLL_SECONDS = 60

    def __init__(self, ctx, paths, options, say: Callable[[str], None] | None = None,
                 api_factory: Callable | None = None, sleep: Callable[[float], None] = time.sleep):
        """paths: ScanPaths; options: ScanRunOptions (batch, thorough, model); api_factory() -> MessageBatchApi
        (default: the archive's transcriber, TranscriberFactory.create - the tests' seam)"""
        self.ctx = ctx
        self.options = options
        self._say = say
        self._sleep = sleep
        self.book = BatchBook(paths.batch_file)
        self.inbox = BatchInbox(paths.batch_inbox)
        self._paths = paths
        self._ledger: ScanLedger | None = None
        self.desk = BatchDesk(self.book, self.inbox, api_factory or self._default_api)
        self.fetched = 0
        self.lost = 0
        self._booked: dict[str, set[str]] = {}       # batch id -> requests with a ledger line (one refresh)
        self._submitted: list[tuple[str, int, list[str], Decimal]] = []     # (stage, requests, labels, estimate)

    @property
    def ledger(self) -> ScanLedger:
        """built on the first fetched answer (a stage's fake paths may have no ledger)"""
        if self._ledger is None:
            self._ledger = ScanLedger(self._paths)
        return self._ledger

    def _default_api(self):
        from ..transcription.transcriber_factory import TranscriberFactory

        return TranscriberFactory.create(self.ctx, None, local=False).batch_api()

    # --- switches ---------------------------------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return bool(self.options.batch or not self.book.empty or self.inbox.keys())

    def submits(self, stage: str) -> bool:
        return bool(self.options.batch) and stage in self.STAGES

    def gate(self, stage: str) -> BatchGate | None:
        """the gate of a paid stage; None when the run uses none (every call direct as before)"""
        return BatchGate(self.desk, self.submits(stage)) if self.active else None

    def attach(self, transcriber, stage: str) -> BatchGate | None:
        """the stage's gate put in front of the transcriber (defer_to); a transcriber without defer_to (a test
        fake) runs as before - None"""
        gate = self.gate(stage)
        if gate is None or not hasattr(transcriber, "defer_to"):
            return None
        transcriber.defer_to(gate)
        return gate

    @property
    def committed(self) -> Decimal:
        return sum((e.estimate_usd for e in self.desk.submitted), Decimal(0))

    @property
    def full(self) -> bool:
        return (self.desk.outbox_bytes >= MessageBatchApi.CHUNK_BYTES
                or self.desk.queued >= MessageBatchApi.CHUNK_REQUESTS)

    # --- the API ----------------------------------------------------------------------------------------------
    def refresh(self) -> BatchRefresh | None:
        """asks the open batches and fetches the ended ones into the inbox (ledger line per answer); None (no
        API) when nothing is open"""
        if not self.book.entries():
            return None
        self._booked = {}
        result = self.desk.refresh(on_result=self._book_cost)
        self.fetched += result.fetched
        self.lost += result.lost
        return result

    def _book_cost(self, entry: BatchEntry, request: BatchRequest, outcome: BatchOutcome) -> None:
        """the ledger line of a fetched answer: paid once it is there, whether a stage takes it or not"""
        booked = self._booked.get(entry.id)
        if booked is None:
            booked = self._booked[entry.id] = self.ledger.booked(entry.id)
        if request.key in booked:
            return
        message = BatchMessage.of(outcome.message)
        model = message.model or ""
        usage = TranscriptionUsage.of_message(message, model)
        slot = request.slot
        self.ledger.append(slot.stage or entry.stage, model, slot.ledger_key or request.key,
                           UsageRecord.usd(usage) or None, usage=UsageRecord.to_dict(usage), batch_id=entry.id,
                           request=request.key)
        booked.add(request.key)

    def submit(self, stage: str, estimate: Decimal) -> str | None:
        """submits what the stage queued (estimate: its batch-price estimate; committed grows per created entry);
        the wait text, or None when nothing was queued"""
        queued = self.desk.queued
        if not queued:
            return None
        entries = self.desk.submit(stage, Decimal(estimate))
        self._submitted.append((stage, queued, [e.label for e in entries], Decimal(estimate)))
        return self.wait_text(stage)

    def waiting(self, stage: str | None = None) -> int:
        return self.desk.waiting(stage)

    def wait_text(self, stage: str) -> str:
        entries = [e for e in self.desk.open_entries() if e.stage == stage]
        labels = ", ".join(e.label for e in entries) or "-"
        estimate = sum((e.estimate_usd for e in entries), Decimal(0))
        return (f"wartet auf Batch: {sum(len(e.requests) for e in entries)} Anfrage(n) der Stufe '{stage}' "
                f"eingereicht ({labels}), geschätzt {CostEstimate.text(estimate)} - '{self.command}' holt ab und "
                "macht weiter ('papierkram scan stand' zeigt den Stand)")

    @property
    def command(self) -> str:
        """the command that continues this run - with its paths, --bis and every option that shapes the requests;
        --gruendlich also when a tie-break waits in a batch or was fetched (only a thorough run takes it)"""
        parts = ["papierkram scan lauf"]
        parts += [f'"{p}"' if any(c.isspace() for c in p) else p for p in self.options.paths]
        if self.options.until:
            parts.append(f"--bis {self.options.until}")
        if self.options.batch:
            parts.append("--batch")
        if self.options.thorough or self._tie_break_waits():
            parts.append("--gruendlich")
        if self.options.model:
            parts.append(f"--modell {self.options.model}")
        return " ".join(parts)

    THOROUGH_STAGE = "drittlesen"       # the ledger stage only a --gruendlich run asks

    def _tie_break_waits(self) -> bool:
        if any(r.slot.stage == self.THOROUGH_STAGE for e in self.book.entries() for r in e.requests.values()):
            return True
        return any((self.inbox.get(cid) or {}).get("stufe") == self.THOROUGH_STAGE for cid in self.inbox.keys())

    def wait(self) -> bool:
        """--warten: polls every POLL_SECONDS (a progress line each time) until a batch was fetched or left the
        book - True; False at once when nothing is open"""
        if not self.book.entries():
            return False
        while True:
            self._sleep(self.POLL_SECONDS)
            result = self.refresh()
            if result is None:
                return True
            self._progress(result)
            if result.changed:
                return True

    def _progress(self, result: BatchRefresh) -> None:
        if self._say is None:
            return
        if result.changed:
            self._say(f"Batch: {result.fetched} Antwort(en) abgeholt, {result.lost} verloren (nicht berechnet) - "
                      "es geht weiter")
            return
        entries = self.book.entries()
        total = sum(len(e.requests) for e in entries)
        done = sum(len(e.requests) - e.counts.get("processing", len(e.requests)) for e in entries)
        self._say(f"Batch: {len(entries)} offen, {done} von {total} Anfrage(n) verarbeitet - nächste Abfrage in "
                  f"{self.POLL_SECONDS} s (Strg+C bricht ab, alles bleibt im Buch)")

    def flush(self) -> None:
        self.desk.flush()

    def settle(self, stage: str, asked) -> int:
        """asked: the ledger stages the run could ask with its options (BatchDesk.settle)"""
        return self.desk.settle(stage, asked)

    def discard(self, ref: str, confirmed: bool) -> list[str]:
        """'scan stand --batch-verwerfen <ref>': without confirmed only the preview (nothing changed); with it the
        batch is canceled at Anthropic as far as possible and taken out of the book - only on Gunnar's word"""
        entry = self.book.find(ref)
        if entry is None:
            open_ = ", ".join(e.label for e in self.book.entries()) or "keine"
            return [f"Batch {ref!r} ist nicht offen (offen: {open_}) - nichts verworfen"]
        what = (f"{entry.label}: Stufe '{entry.stage}', {len(entry.requests)} Anfrage(n), eingereicht "
                f"{entry.submitted}, geschätzt {CostEstimate.text(entry.estimate_usd)}")
        if not confirmed:
            return [f"Vorschau, Gunnar - verworfen würde {what}.",
                    "  Ein laufender Batch wird bei Anthropic abgebrochen; was er schon verarbeitet hat, wird "
                    "berechnet und nie abgeholt. Die Anfragen werden beim nächsten Lauf neu gestellt (und neu "
                    "bezahlt).",
                    "  Wirklich verwerfen: derselbe Befehl mit --ja."]
        notes_before = len(self.desk.notes)
        self.desk.discard(ref)
        return [f"Verworfen, Gunnar: {what}."] + [f"  Hinweis: {n}" for n in self.desk.notes[notes_before:]]

    # --- report -----------------------------------------------------------------------------------------------
    def lines(self) -> list[str]:
        """section 'Batch' of the run report ([] when the run used no batch)"""
        if not (self.active or self._submitted or self.fetched or self.lost):
            return []
        submitted = "; ".join(f"{stage} {n} ({', '.join(labels) or 'unklar'})"
                              for stage, n, labels, _ in self._submitted) or "nichts"
        lines = [f"Batch: eingereicht {submitted}; abgeholt {self.fetched}, verloren (nicht berechnet, neu gestellt) "
                 f"{self.lost}, wartend {self.waiting()}; zugesagt {CostEstimate.text(self.committed)}"]
        lines += [f"  Hinweis: {note}" for note in self.desk.notes]
        return lines

    def to_dict(self) -> dict:
        return {"eingereicht": [{"stufe": stage, "anfragen": n, "batches": labels, "geschaetzt_usd": str(estimate)}
                                for stage, n, labels, estimate in self._submitted],
                "abgeholt": self.fetched, "verloren": self.lost, "wartend": self.waiting(),
                "zugesagt_usd": str(self.committed), "hinweise": list(self.desk.notes)}

    def status_lines(self) -> list[str]:
        """for 'scan stand' (no API): the open batches and the answers fetched but not yet taken"""
        entries = self.book.entries()
        answers = self.inbox.keys()
        if not entries and not answers:
            return ["Batch: nichts offen"]
        lines = [f"Batch: {len(entries)} offen, {len(answers)} abgeholte Antwort(en) im Eingang"]
        for e in entries:
            counts = ", ".join(f"{k} {v}" for k, v in e.counts.items() if v) or "noch kein Stand"
            state = " (Einreichen unklar)" if e.status == BatchEntry.UNCLEAR else ""
            lines.append(f"  {e.label}{state}: Stufe '{e.stage}', {len(e.requests)} Anfrage(n), eingereicht "
                         f"{e.submitted}, läuft ab {e.expires_at or '?'}, geschätzt "
                         f"{CostEstimate.text(e.estimate_usd)}; Stand: {counts}")
        if answers:
            lines.append(f"  im Eingang {self.inbox.directory}: {len(answers)} Antwort(en), schon im Kostenbuch - "
                         "der nächste 'papierkram scan lauf' nimmt, was er noch braucht, und räumt den Rest")
        return lines

    def status_dict(self) -> dict:
        return {"offen": [{"nr": e.nr, "id": e.id, "status": e.status, "stufe": e.stage, "anfragen": len(e.requests),
                           "eingereicht": e.submitted, "laeuft_ab": e.expires_at,
                           "geschaetzt_usd": str(e.estimate_usd), "zaehler": dict(e.counts)}
                          for e in self.book.entries()],
                "im_eingang": len(self.inbox.keys())}
