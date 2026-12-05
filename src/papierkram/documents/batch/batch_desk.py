"""The machine of the batch path: book (open batches), inbox (fetched results), outbox (requests queued in
this process for the next submit). A request is identified by its BatchSlot: the subject that waits and the
compat hash an answer must match (batch_slot.py).

answer(slot, name, params, submit) - asked by every gated call, in worker threads (one lock):
  1. the subject is in an OPEN entry of the book (laeuft or unklar) -> BatchPendingError(queued=False), whatever
     the parameters are now; inbox files of an open entry (a fetch that broke off) do not count yet;
     already in the outbox -> BatchPendingError(queued=True);
  2. the inbox has an answer for the subject (not yet taken in this process):
     succeeded and compat equal -> taken, the BatchMessage is returned (a refusal also marks the subject direct:
     the next attempt goes direct with the server-side fallback);
     succeeded but compat different -> stale: paid and booked when it was fetched, not usable: the file goes, a
     note, on with 3; errored/expired/canceled -> not billed: the file goes, the failure is counted, on with 3;
  3. the subject is marked direct, or has MAX_FAILURES unbilled failures -> DIRECT;
  4. submit false -> DIRECT;  5. queued in the outbox -> BatchPendingError(queued=True).
state(slot): 'wartet' (open entry or outbox), 'da' (a matching succeeded answer waits), 'direkt', 'neu'.
done(slot): the stage stored the call's answer (fetched or direct, also a paid failure it recorded). flush()
removes the inbox files of the confirmed slots only and clears their subjects' direct marks and failures; an answer
taken but not confirmed (Ctrl+C, a crash of the stage) stays in the inbox and is taken again next time.

submit(stage, estimate_usd): the outbox in parts (MessageBatchApi.chunks); per part FIRST the intent in the
book (unklar, saved), THEN create, then confirm (laeuft). submitted: every entry this process created or left
unclear (their estimates count against the run's budget). A definite failure of create (4xx except 408/409/429,
authentication) drops that part's intent and raises; an unclear one (connection, timeout, 5xx, 408/409/429)
leaves it 'unklar' and raises a BatchError - the next refresh looks for the batch instead of sending it again.
The outbox is empty afterwards either way.

refresh(on_result=None): every entry on its own (an error of one is a note, the others go on). laeuft: retrieve;
ended -> stream the results into the inbox, on_result(entry, request, outcome) for every succeeded one at once
(the caller books its cost - idempotently: a broken-off fetch is repeated), requests without a result line count
as expired (with the API's counts in a note), close the entry, delete the batch at Anthropic (a failure there is a
note). 404 or results no longer available: lost like expired. unklar: all unclear entries together - every batch
of the account created from 'earliest submitted - UNCLEAR_SLACK' on and unknown to the book is a candidate; an
ended candidate belongs to the entry whose custom_ids it holds (adopted, fetched, closed, deleted), one holding
none of any open entry is foreign (remembered, never touched); an entry is dropped ('kam nie an') only when no
candidate runs any more. settle(stage, asked): removes the inbox files of a stage that ended without needing
them - only of the ledger stages this run could ask.
discard(ref): Gunnar's way out for an entry that cannot be resolved (cancel at Anthropic as far as possible).

A request's custom_id in the batch is unique per entry (BatchEntry.wire_id: the entry's random tag + the key):
an older batch of the same subject (a discarded or wrongly dropped unclear entry, a lost book) is never adopted.
Limits: an answer is only matched by subject and compat - nothing else can tell whether the API created a batch
when the create call failed unclear; a batch created but never listed (deleted in the Console) is lost and its
requests are asked again. The desk's clock dates the submits and fetches. The API is built only when something is
really submitted or asked (api_factory())."""
from __future__ import annotations

import datetime as dt
import threading
from decimal import Decimal
from typing import Callable

from ..transcription.errors import ApiAuthenticationError, ApiCallError, BatchPendingError, TranscriptionError
from .batch_book import BatchBook
from .batch_entry import BatchEntry
from .batch_error import BatchError
from .batch_gate import BatchGate
from .batch_inbox import BatchInbox
from .batch_message import BatchMessage
from .batch_outcome import BatchOutcome
from .batch_refresh import BatchRefresh
from .batch_request import BatchRequest
from .batch_slot import BatchSlot
from .batch_snapshot import BatchSnapshot
from .message_batch_api import MessageBatchApi


class BatchDesk:
    MAX_FAILURES = 2
    UNCLEAR_SLACK = dt.timedelta(hours=1)
    UNCLEAR_STATUS = (408, 409, 429)
    GONE_STATUS = 404
    CENT = Decimal("0.01")
    HERE, WAITING, DIRECT, NEW = "da", "wartet", "direkt", "neu"

    def __init__(self, book: BatchBook, inbox: BatchInbox, api_factory: Callable[[], MessageBatchApi],
                 now: Callable[[], dt.datetime] = dt.datetime.now):
        self.book = book
        self.inbox = inbox
        self._api_factory = api_factory
        self._api: MessageBatchApi | None = None
        self._now = now
        self._lock = threading.RLock()
        self._outbox: dict[str, BatchRequest] = {}
        self._outbox_bytes = 0
        self._taken: dict[str, BatchSlot] = {}       # taken from the inbox since the last flush
        self._done: dict[str, BatchSlot] = {}        # confirmed as stored since the last flush
        self._kept: set[str] = set()                 # taken, never confirmed: settle leaves them
        self._refused: set[str] = set()              # taken refusals not retried direct since: done keeps the mark
        self.submitted: list[BatchEntry] = []
        self.notes: list[str] = []

    # --- the gate's questions ---------------------------------------------------------------------------------
    def answer(self, slot: BatchSlot, name: str, params: dict, submit: bool):
        with self._lock:
            entry = self.book.pending(slot)
            if entry is not None:
                raise BatchPendingError(f"{name}: wartet auf Batch {entry.label}", queued=False)
            cid = slot.key
            if cid in self._outbox:
                raise BatchPendingError(f"{name}: für den nächsten Batch vorgemerkt", queued=True)
            message = self._from_inbox(slot, name)
            if message is not None:
                return message
            if self._direct(slot.subject) or not submit:
                self._refused.discard(cid)          # done(slot) now confirms this direct call
                return BatchGate.DIRECT
            request = BatchRequest(slot, name, MessageBatchApi.wire_params(params))
            self._outbox[cid] = request
            self._outbox_bytes += MessageBatchApi.size(request)
            raise BatchPendingError(f"{name}: für den nächsten Batch vorgemerkt", queued=True)

    def _from_inbox(self, slot: BatchSlot, name: str) -> BatchMessage | None:
        cid = slot.key
        if cid in self._taken:
            return None
        stored = self.inbox.get(cid)
        if stored is None:
            return None
        if stored["art"] == BatchOutcome.SUCCEEDED:
            if stored["gegenstand"] == slot.subject and stored["passt"] == slot.compat:
                self._taken[cid] = slot
                message = BatchMessage.of(stored["nachricht"])
                if message.stop_reason == "refusal":
                    self.book.mark_direct(slot.subject)
                    self._refused.add(cid)
                return message
            self.inbox.remove(cid)
            self.notes.append(f"{name}: abgeholte Batch-Antwort passt nicht mehr zur Anfrage (bezahlt und im "
                              "Kostenbuch) - verworfen, die Anfrage wird neu gestellt")
            return None
        self.inbox.remove(cid)
        failures = self.book.fail(slot.subject)
        then = "geht beim nächsten Versuch direkt" if failures >= self.MAX_FAILURES else "wird erneut gestellt"
        self.notes.append(f"{name}: Batch-Ergebnis {stored['art']} (nicht berechnet"
                          + (f", {stored['fehler']}" if stored["fehler"] else "") + f") - {then}")
        return None

    def _direct(self, subject: str) -> bool:
        return self.book.is_direct(subject) or self.book.failures(subject) >= self.MAX_FAILURES

    def state(self, slot: BatchSlot) -> str:
        with self._lock:
            cid = slot.key
            if cid in self._outbox or self.book.pending(slot) is not None:
                return self.WAITING
            if cid not in self._taken:
                stored = self.inbox.get(cid)
                if (stored is not None and stored["art"] == BatchOutcome.SUCCEEDED
                        and stored["gegenstand"] == slot.subject and stored["passt"] == slot.compat):
                    return self.HERE
            return self.DIRECT if self._direct(slot.subject) else self.NEW

    def done(self, slot: BatchSlot) -> None:
        with self._lock:
            self._done[slot.key] = slot

    @property
    def queued(self) -> int:
        with self._lock:
            return len(self._outbox)

    @property
    def outbox_bytes(self) -> int:
        """the wire size of everything queued (the stage submits early from MessageBatchApi.CHUNK_BYTES on)"""
        with self._lock:
            return self._outbox_bytes

    def open_entries(self) -> list[BatchEntry]:
        with self._lock:
            return self.book.entries()

    def waiting(self, stage: str | None = None) -> int:
        """requests in open batches (of the run stage)"""
        with self._lock:
            return sum(len(e.requests) for e in self.book.entries() if stage is None or e.stage == stage)

    def flush(self) -> None:
        with self._lock:
            for cid, slot in self._done.items():
                if cid in self._taken:
                    self.inbox.remove(cid)
                    self._kept.discard(cid)
                if cid not in self._refused:        # a stored refusal is no success: the next try goes direct
                    self.book.clear(slot.subject)
            self._kept |= set(self._taken) - set(self._done)
            self._taken.clear()
            self._done.clear()
            self._refused.clear()

    def settle(self, stage: str, asked) -> int:
        """the inbox files of the run stage that nobody took (stale plans, removed pages): removed with a note;
        asked: the ledger stages (BatchSlot.stage) this run could have asked with its options - an answer of any
        other (a tie-break fetched while this run is not thorough) stays for the run that asks for it. Files of
        open entries and answers taken but not confirmed stay. The number removed."""
        asked = set(asked)
        with self._lock:
            open_ids = {cid for e in self.book.entries() for cid in e.requests}
            paid = unbilled = 0
            for cid in self.inbox.keys():
                if cid in open_ids or cid in self._taken or cid in self._kept:
                    continue
                stored = self.inbox.get(cid)
                if stored["lauf_stufe"] != stage or stored["stufe"] not in asked:
                    continue
                self.inbox.remove(cid)
                if stored["art"] == BatchOutcome.SUCCEEDED:
                    paid += 1
                else:
                    unbilled += 1
            if paid:
                self.notes.append(f"{paid} abgeholte Antwort(en) der Stufe '{stage}' wurden nicht mehr gebraucht - "
                                  "bezahlt und im Kostenbuch; entfernt")
            if unbilled:
                self.notes.append(f"{unbilled} gescheiterte Batch-Anfrage(n) der Stufe '{stage}' wurden nicht mehr "
                                  "gebraucht (nicht berechnet); entfernt")
            return paid + unbilled

    # --- submit -------------------------------------------------------------------------------------------------
    def submit(self, stage: str, estimate_usd: Decimal) -> list[BatchEntry]:
        with self._lock:
            if not self._outbox:
                return []
            outbox, self._outbox, self._outbox_bytes = self._outbox, {}, 0
            api = self._api_get()
            parts = api.chunks(list(outbox.values()))
            shares = self._shares(Decimal(estimate_usd), [len(p) for p in parts])
            entries = []
            for part, share in zip(parts, shares):
                entry = self.book.add_intent(stage, part, share, submitted=self._now())
                try:
                    snapshot = api.create(part, entry.wire_id)
                except ApiCallError as e:
                    if self._definite(e):
                        self.book.drop(entry)
                        raise
                    self.submitted.append(entry)
                    raise BatchError(f"Einreichen unklar ({entry.label}, {len(part)} Anfrage(n) der Stufe {stage!r}: "
                                     f"{e}) - der nächste Lauf sucht den Batch bei Anthropic, statt neu zu senden"
                                     ) from None
                self.book.confirm(entry, snapshot)
                self.submitted.append(entry)
                entries.append(entry)
            return entries

    @classmethod
    def _definite(cls, e: ApiCallError) -> bool:
        """the API surely did not create the batch"""
        if isinstance(e, ApiAuthenticationError):
            return True
        return e.status is not None and 400 <= e.status < 500 and e.status not in cls.UNCLEAR_STATUS

    @classmethod
    def _shares(cls, estimate: Decimal, sizes: list[int]) -> list[Decimal]:
        """the estimate split by requests per part, in cents; the last part takes the rest"""
        total = sum(sizes)
        shares = [(estimate * n / total).quantize(cls.CENT) for n in sizes[:-1]]
        return shares + [estimate - sum(shares, Decimal(0))]

    # --- refresh ------------------------------------------------------------------------------------------------
    def refresh(self, on_result: Callable | None = None) -> BatchRefresh:
        with self._lock:
            result = BatchRefresh()
            entries = self.book.entries()
            if not entries:
                return result
            api = self._api_get()
            for entry in [e for e in entries if e.status == BatchEntry.RUNNING]:
                try:
                    self._refresh_running(api, entry, result, on_result)
                except TranscriptionError as e:
                    if isinstance(e, ApiCallError) and e.status == self.GONE_STATUS:
                        self._lose(entry, result, "bei Anthropic nicht mehr vorhanden (404)")
                    else:
                        result.open += 1
                        result.notes.append(f"{entry.label}: Stand nicht abgefragt ({e}) - der nächste Lauf "
                                            "versucht es wieder")
            unclear = [e for e in entries if e.status == BatchEntry.UNCLEAR]
            if unclear:
                try:
                    self._refresh_unclear(api, unclear, result, on_result)
                except TranscriptionError as e:
                    still = [x for x in self.book.entries() if x.status == BatchEntry.UNCLEAR]
                    result.open += len(still)
                    result.notes.append(f"unklare Einreichung(en) {', '.join(x.label for x in still)} nicht geklärt "
                                        f"({e}) - der nächste Lauf versucht es wieder")
            self.notes += result.notes
            return result

    def _refresh_running(self, api: MessageBatchApi, entry: BatchEntry, result: BatchRefresh, on_result) -> None:
        snapshot = api.retrieve(entry.id)
        self.book.update(entry, snapshot)
        if not snapshot.ended:
            result.open += 1
            return
        if not snapshot.has_results:
            self._lose(entry, result, "Ergebnisse bei Anthropic nicht mehr abrufbar")
            return
        if self._fetch(api, snapshot, self._owners([entry]), result, on_result) is None:
            self._missing(entry, set(), result)
            self._close(api, entry, result)

    def _refresh_unclear(self, api: MessageBatchApi, unclear: list[BatchEntry], result: BatchRefresh,
                         on_result) -> None:
        owners = self._owners(unclear)
        since = min(MessageBatchApi.instant(e.submitted) for e in unclear) - self.UNCLEAR_SLACK
        known = self.book.known_ids()
        waiting: list[str] = []
        resolved: list[BatchEntry] = []
        for snapshot in api.since(since):
            if snapshot.id in known:
                continue
            if not snapshot.ended or not snapshot.has_results:
                waiting.append(snapshot.id)
                continue
            owner = self._fetch(api, snapshot, owners, result, on_result)
            if owner is None:
                self.book.foreign(snapshot.id)
                result.notes.append(f"Batch {snapshot.id} gehört nicht zu diesem Archiv - bleibt unberührt")
                continue
            resolved.append(owner)
            owners = {wire: o for wire, o in owners.items() if o[0] is not owner}
        for entry in unclear:
            if any(entry is r for r in resolved):
                continue
            if waiting:
                self.book.note_candidates(entry, waiting)
                result.open += 1
                continue
            self.book.drop(entry)
            result.closed += 1
            result.notes.append(f"Einreichen {entry.label} vom {entry.submitted} ({len(entry.requests)} Anfrage(n) "
                                f"der Stufe {entry.stage!r}) kam nie an - die Anfragen werden neu gestellt")

    @staticmethod
    def _owners(entries: list[BatchEntry]) -> dict[str, tuple[BatchEntry, BatchRequest]]:
        """custom_id in the batch -> (entry, request) for the entries (unique per entry: BatchEntry.wire_id)"""
        return {wire: (e, r) for e in entries for wire, r in e.wire_ids().items()}

    def _fetch(self, api: MessageBatchApi, snapshot: BatchSnapshot,
               owners: dict[str, tuple[BatchEntry, BatchRequest]], result: BatchRefresh,
               on_result) -> BatchEntry | None:
        """the results of an ended batch into the inbox for the entry that owns their custom_ids (adopted when it
        was unclear); then the requests without a line count as expired and the entry is closed. None: the batch
        holds no request of any entry in owners"""
        owner: BatchEntry | None = None
        seen: set[str] = set()
        for outcome in api.results(snapshot.id):
            entry, request = owners.get(outcome.custom_id, (None, None))
            if entry is None or (owner is not None and entry is not owner):
                continue
            if owner is None:
                owner = entry
                if entry.status != BatchEntry.RUNNING:
                    self.book.confirm(entry, snapshot)
                    result.notes.append(f"{entry.label} nach unklarem Einreichen ({entry.submitted}) gefunden und "
                                        "übernommen")
            self._put(owner, request, outcome, result, on_result)
            seen.add(request.key)
        if owner is not None:
            self._missing(owner, seen, result)
            self._close(api, owner, result)
        return owner

    def _put(self, entry: BatchEntry, request: BatchRequest, outcome: BatchOutcome, result: BatchRefresh,
             on_result) -> None:
        self.inbox.put(request, outcome, entry.id, entry.stage, when=self._now())
        if outcome.succeeded:
            result.fetched += 1
            if on_result is not None:
                on_result(entry, request, outcome)
        else:
            result.lost += 1

    def _missing(self, entry: BatchEntry, seen: set[str], result: BatchRefresh) -> None:
        """requests of an ended batch without a result line: expired (the API promises a line for every one)"""
        missing = [r for cid, r in entry.requests.items() if cid not in seen]
        if not missing:
            return
        counts = ", ".join(f"{k} {v}" for k, v in entry.counts.items()) or "unbekannt"
        result.notes.append(f"{entry.label}: {len(missing)} Anfrage(n) ohne Ergebniszeile (Stand der API: {counts}) "
                            "- gelten als abgelaufen und werden neu gestellt")
        for request in missing:
            self._put(entry, request, BatchOutcome(request.key, "expired"), result, None)

    def _lose(self, entry: BatchEntry, result: BatchRefresh, why: str) -> None:
        """the batch is gone: its requests count as expired (a succeeded answer of it already in the inbox stays)"""
        lost = 0
        for cid, request in entry.requests.items():
            stored = self.inbox.get(cid)
            if stored is not None and stored["batch"] == entry.id and stored["art"] == BatchOutcome.SUCCEEDED:
                continue
            self._put(entry, request, BatchOutcome(cid, "expired"), result, None)
            lost += 1
        self.book.close(entry)
        result.closed += 1
        result.notes.append(f"{entry.label}: {why} - {lost} Anfrage(n) gelten als abgelaufen und werden neu gestellt")

    def _close(self, api: MessageBatchApi, entry: BatchEntry, result: BatchRefresh) -> None:
        self.book.close(entry)
        result.closed += 1
        try:
            api.delete(entry.id)
        except TranscriptionError as e:
            result.notes.append(f"{entry.label}: abgeholt, Löschen bei Anthropic gescheitert ({e}) - die Daten "
                                "verfallen dort nach 29 Tagen")

    # --- way out ------------------------------------------------------------------------------------------------
    def discard(self, ref: str, cancel: bool = True) -> BatchEntry:
        """takes an open entry ('B3' or its batch id) out of the book; its requests are free again. cancel: the
        batch is canceled at Anthropic as far as possible (a failure is a note) - what it processed is billed and
        never fetched"""
        with self._lock:
            entry = self.book.find(ref)
            if entry is None:
                raise BatchError(f"Batch {ref!r} ist nicht offen - 'papierkram scan stand' zeigt die offenen")
            if cancel and entry.id:
                try:
                    self._api_get().cancel(entry.id)
                except TranscriptionError as e:
                    self.notes.append(f"{entry.label}: Abbrechen bei Anthropic gescheitert ({e})")
            self.book.close(entry)
            self.notes.append(f"{entry.label} verworfen: {len(entry.requests)} Anfrage(n) der Stufe "
                              f"{entry.stage!r} werden neu gestellt")
            return entry

    def _api_get(self) -> MessageBatchApi:
        if self._api is None:
            self._api = self._api_factory()
        return self._api
