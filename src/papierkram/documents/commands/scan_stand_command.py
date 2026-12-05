"""papierkram scan stand [--json] [--batch-verwerfen B-NR [--ja]]: the page accounting of the scan cache so far
(ScanStatus); its section 'batch' names the open batches of 'scan lauf --batch' from the batch book.

Fetching (Gunnar 2026-12-05: always): while the batch book has open entries, the command first asks them and fetches
the ended ones into the batch inbox (ScanBatch.refresh: free, sends no document, needs the key, holds the archive's
run lock; the ledger line of every fetched answer is written then, the next 'scan lauf' takes the answers). Without
open entries no API is asked. Without network or key, or while an archive run holds the lock: one clear line
('Batch-Stand nicht abgefragt: ...') and the local status, exit code 0 - never a crash, nothing swallowed.

--batch-verwerfen B-NR (or msgbatch_...): Gunnar's way out for a batch that cannot be resolved. Without --ja only
the preview (nothing changed, no API); with --ja under the run lock: canceled at Anthropic as far as possible,
taken out of the book, its requests are asked again by the next run (ScanBatch.discard). Only on Gunnar's word."""
from __future__ import annotations

import json

from ...cli.command import Command
from ..intake.archive_run_busy_error import ArchiveRunBusyError
from ..intake.archive_run_lock import ArchiveRunLock
from ..batch.batch_error import BatchError
from ..scan.scan_batch import ScanBatch
from ..scan.scan_run_options import ScanRunOptions
from ..scan.scan_status import ScanStatus
from ..scan.scan_store import ScanStore
from ..transcription.errors import TranscriptionError


class ScanStandCommand(Command):
    def configure(self, parser):
        parser.add_argument("--json", action="store_true", help="Ergebnis als JSON (für Agenten)")
        parser.add_argument("--batch-verwerfen", metavar="B-NR",
                            help="einen offenen Batch (B3 oder msgbatch_...) verwerfen: ohne --ja nur die Vorschau; "
                                 "mit --ja bei Anthropic abbrechen und aus dem Buch nehmen - was er schon "
                                 "verarbeitet hat, wird berechnet und nie abgeholt, die Anfragen werden neu gestellt")
        parser.add_argument("--ja", action="store_true", help="mit --batch-verwerfen: wirklich verwerfen")

    def run(self, args, ctx) -> int:
        store = ScanStore(ctx.data_dir)
        if args.ja and not args.batch_verwerfen:
            ctx.output.error("Gunnar, --ja gibt es nur mit --batch-verwerfen - nichts getan.")
            return 2
        if args.batch_verwerfen:
            return self._discard(ctx, store, args.batch_verwerfen, args.ja, args.json)
        fetched = self._fetch(ctx, store)
        status = ScanStatus(store)
        if args.json:
            data = status.to_dict()
            if fetched is not None:
                data["abgeholt"] = fetched
            ctx.output.line(json.dumps(data, ensure_ascii=False, indent=2))
            return 0
        if fetched is not None:
            if fetched["fehler"]:
                ctx.output.line(f"Gunnar, Batch-Stand nicht abgefragt: {fetched['fehler']} - unten der lokale Stand.")
            else:
                ctx.output.line(f"Gunnar, Batch abgefragt: {fetched['abgeholt']} Antwort(en) abgeholt (im "
                                f"Kostenbuch), {fetched['verloren']} verloren (nicht berechnet, der nächste Lauf "
                                f"stellt sie neu), {fetched['offen']} Batch(es) laufen noch - der nächste "
                                "'papierkram scan lauf' nimmt das Abgeholte.")
            for note in fetched["hinweise"]:
                ctx.output.line(f"  Hinweis: {note}")
        for line in status.lines():
            ctx.output.line(line)
        return 0

    @staticmethod
    def _batch(ctx, store: ScanStore) -> ScanBatch:
        """a ScanBatch reading the book afresh: the one that changes the book is built only under the run lock (a
        copy read before it would write back a stale book and forget the batch a run submitted in between)"""
        return ScanBatch(ctx, store.paths, ScanRunOptions())

    @classmethod
    def _fetch(cls, ctx, store: ScanStore) -> dict | None:
        """ScanBatch.refresh under the run lock; None when no batch is open (no API asked); 'fehler': why it could
        not ask (no key, no network, the lock held by a run, a broken book) - the status is shown anyway"""
        batch = None
        try:
            if not cls._batch(ctx, store).book.entries():       # a look only: this copy is never written
                return None
            with ArchiveRunLock(ctx.data_dir):
                batch = cls._batch(ctx, store)
                result = batch.refresh()
        except (TranscriptionError, ArchiveRunBusyError, BatchError) as e:
            return {"fehler": str(e), "abgeholt": 0, "verloren": 0, "offen": cls._open(ctx, store),
                    "hinweise": list(batch.desk.notes) if batch is not None else []}
        if result is None:
            return None
        return {"fehler": None, "abgeholt": result.fetched, "verloren": result.lost, "offen": result.open,
                "hinweise": list(result.notes)}

    @classmethod
    def _open(cls, ctx, store: ScanStore) -> int | None:
        """the open entries of the book as it is now (None: the book cannot be read)"""
        try:
            return len(cls._batch(ctx, store).book.entries())
        except BatchError:
            return None

    @classmethod
    def _discard(cls, ctx, store: ScanStore, ref: str, confirmed: bool, as_json: bool) -> int:
        batch = cls._batch(ctx, store)
        if batch.book.find(ref) is None:
            for line in batch.discard(ref, confirmed=False):
                ctx.output.error(f"Gunnar, {line}")
            return 1
        if confirmed:
            with ArchiveRunLock(ctx.data_dir):
                batch = cls._batch(ctx, store)                  # the book as it is under the lock
                lines = batch.discard(ref, confirmed=True)
        else:
            lines = batch.discard(ref, confirmed=False)
        if as_json:
            ctx.output.line(json.dumps({"verwerfen": ref, "bestaetigt": confirmed, "meldung": lines,
                                        "batch": batch.status_dict()}, ensure_ascii=False, indent=2))
            return 0
        for line in lines:
            ctx.output.line(line)
        return 0
