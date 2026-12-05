"""BatchDesk against FakeBatchSdk: submitting (intent in the book before create, no SDK retry, no transport
options), the slot rules (a subject waits whatever its parameters; a stale answer is dropped and asked again),
fetching (each answer once, done/flush, delete after fetching), expired/errored/missing -> asked again, two
failures -> direct, a refusal -> direct next time, unclear submits (created or not, two at once, many newer
batches, a clock ahead) -> adopted or dropped, a foreign batch untouched, one broken entry does not stop the
others, 404 / results gone / discard free the requests. No network, invented requests."""
import datetime as dt
import json
from decimal import Decimal
from unittest import mock

import anthropic

from documents.batch.batch_case import BatchCase, page_params, page_slot
from documents.transcription.fake_sdk_client import answer, connection_error, message, status_error
from papierkram.documents.batch.batch_entry import BatchEntry
from papierkram.documents.batch.batch_error import BatchError
from papierkram.documents.batch.batch_gate import BatchGate
from papierkram.documents.batch.batch_message import BatchMessage
from papierkram.documents.batch.batch_slot import BatchSlot
from papierkram.documents.batch.message_batch_api import MessageBatchApi
from papierkram.documents.transcription.errors import ApiCallError, BatchPendingError


class DeskCase(BatchCase):
    def queue(self, *pages, **kw):
        for n in pages:
            with self.assertRaises(BatchPendingError) as caught:
                self.ask(n, **kw)
            self.assertTrue(caught.exception.queued)

    def submitted(self, *pages, stage: str = "lesen") -> str:
        self.queue(*pages)
        self.desk.submit(stage, Decimal("0.20"))
        return self.sdk.last_batch_id()

    def waits(self, n: int, **kw) -> None:
        with self.assertRaises(BatchPendingError) as caught:
            self.ask(n, **kw)
        self.assertFalse(caught.exception.queued)


class SubmitTest(DeskCase):
    def test_nothing_queued_needs_no_api(self):
        self.assertEqual(self.desk.submit("lesen", Decimal("1")), [])
        self.assertEqual(self.desk.refresh().open, 0)
        self.assertEqual(self.factory_calls, 0)

    def test_queue_and_submit_intent_before_create(self):
        self.queue(1, 2)
        self.queue(1)                                       # asked twice: still one request
        self.assertEqual(self.desk.queued, 2)
        self.assertGreater(self.desk.outbox_bytes, 0)
        self.assertEqual(self.state(1), "wartet")
        seen = []
        create = self.sdk.messages.batches.create

        def spy(requests):
            seen.append(json.loads((self.tmp / "batch.json").read_text(encoding="utf-8")))
            return create(requests)

        self.sdk.messages.batches.create = spy
        [entry] = self.desk.submit("lesen", Decimal("0.50"))
        self.assertEqual(seen[0]["batches"][0]["status"], "unklar", "the intent is saved before create")
        self.assertEqual(seen[0]["version"], 3)
        self.assertEqual((entry.status, entry.nr), (BatchEntry.RUNNING, 1))
        self.assertEqual(entry.id, self.sdk.last_batch_id())
        self.assertEqual(self.desk.queued, 0)
        self.assertEqual(self.desk.outbox_bytes, 0)
        [(_, body)] = self.sdk.created
        self.assertEqual(set(body), {entry.wire_id(self.cid(1)), entry.wire_id(self.cid(2))})
        self.assertEqual(body[entry.wire_id(self.cid(1))], {k: v for k, v in page_params(1).items()
                                             if k not in ("betas", "fallbacks")})
        self.assertEqual(self.sdk.options[-1]["max_retries"], 0)
        self.assertEqual(self.sdk.direct, [], "nothing sent direct")
        self.assertEqual(self.desk.waiting("lesen"), 2)
        self.assertEqual(self.desk.waiting("kopf"), 0)
        self.assertEqual(self.desk.submitted, [entry])
        book = json.loads((self.tmp / "batch.json").read_text(encoding="utf-8"))
        self.assertNotIn("Seite 1: erfundener Text", json.dumps(book), "no parameters in the book")

    def test_wire_params_share_the_image_data(self):
        data = "QUFB" * 1000
        params = {"model": "m", "max_tokens": 10, "messages": [{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}]}]}
        wire = MessageBatchApi.wire_params(params)
        self.assertIs(wire["messages"][0]["content"][0]["source"]["data"], data, "the base64 text is not copied")

    def test_parts_share_the_estimate(self):
        self.queue(1, 2, 3)
        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 2):
            entries = self.desk.submit("lesen", Decimal("1.00"))
        self.assertEqual([len(e.requests) for e in entries], [2, 1])
        self.assertEqual([e.nr for e in entries], [1, 2])
        self.assertEqual(sum(e.estimate_usd for e in entries), Decimal("1.00"))

    def test_w6_part_two_fails_definitely_part_one_counts(self):
        self.queue(1, 2)
        create = self.sdk.messages.batches.create
        calls = []

        def second_fails(requests):
            calls.append(1)
            if len(calls) == 2:
                raise status_error(anthropic.BadRequestError, 400, "erfunden ungültig")
            return create(requests)

        self.sdk.messages.batches.create = second_fails
        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 1), self.assertRaises(ApiCallError):
            self.desk.submit("lesen", Decimal("1.00"))
        [entry] = self.book.entries()
        self.assertEqual(self.desk.submitted, [entry], "the created part counts against the budget")
        self.assertEqual(entry.estimate_usd, Decimal("0.50"))
        self.assertEqual(self.desk.queued, 0)

    def test_without_submit_new_requests_go_direct(self):
        self.assertIs(self.ask(1, submit=False), BatchGate.DIRECT)
        self.assertEqual(self.state(1), "neu")

    def test_definite_failure_drops_the_intent(self):
        self.queue(1)
        self.sdk.fail_create(status_error(anthropic.BadRequestError, 400, "erfunden ungültig"))
        with self.assertRaises(ApiCallError):
            self.desk.submit("lesen", Decimal("0.10"))
        self.assertEqual(self.book.entries(), [])
        self.assertEqual(self.desk.submitted, [])
        self.queue(1)                                       # free again


class SlotTest(DeskCase):
    def test_subject_waits_whatever_the_params(self):
        self.submitted(1)
        self.waits(1, effort="high")                        # another effort (--gruendlich forgotten)
        self.waits(1, version="v2")                         # another prompt version
        self.waits(1, submit=False, effort="high")          # an immediate run sends nothing for it
        self.assertEqual(self.state(1, version="v2"), "wartet")
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 1)

    def test_stale_answer_is_dropped_and_asked_again(self):
        self.submitted(1)
        self.sdk.finish()
        self.desk.refresh()
        self.assertEqual(self.state(1), "da")
        self.assertEqual(self.state(1, version="v2"), "neu")
        with self.assertRaises(BatchPendingError) as caught:
            self.ask(1, version="v2")
        self.assertTrue(caught.exception.queued, "stale: asked again")
        self.assertNotIn(self.cid(1), self.inbox.keys())
        self.assertTrue(any("passt nicht mehr" in n for n in self.desk.notes))


class FetchTest(DeskCase):
    def test_fetch_each_answer_once_done_flush_and_delete(self):
        batch_id = self.submitted(1, 2)
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.open), (0, 1))
        self.assertEqual(self.book.entries()[0].counts["processing"], 2)
        self.sdk.finish()
        booked = []
        result = self.desk.refresh(on_result=lambda entry, request, outcome: booked.append(
            (entry.id, request.slot.ledger_key, outcome.kind)))
        self.assertEqual((result.fetched, result.lost, result.open), (2, 0, 0))
        self.assertEqual(sorted(booked), [(batch_id, "page1", "succeeded"), (batch_id, "page2", "succeeded")])
        self.assertEqual(self.book.entries(), [])
        self.assertEqual(self.sdk.deleted, [batch_id])
        self.assertEqual(self.state(1), "da")
        answer = self.ask(1)
        self.assertIsInstance(answer, BatchMessage)
        self.assertEqual(answer.usage.service_tier, "batch")
        self.assertEqual(self.state(1), "neu", "taken: not handed out twice")
        self.queue(1)                                       # a second attempt is a new request
        self.desk.done(page_slot(1))
        self.desk.flush()
        self.assertEqual(self.inbox.keys(), [self.cid(2)])

    def test_w7_taken_without_done_stays(self):
        self.submitted(1)
        self.sdk.finish()
        self.desk.refresh()
        self.assertIsInstance(self.ask(1), BatchMessage)
        self.desk.flush()                                   # Ctrl+C: the stage never confirmed it
        self.assertEqual(self.inbox.keys(), [self.cid(1)])
        self.assertEqual(self.desk.settle("lesen", ("lesen",)), 0, "kept for the next run")
        self.assertIsInstance(self.ask(1), BatchMessage, "taken again after the flush")
        self.desk = self.new_desk()                         # the next run
        self.assertIsInstance(self.ask(1), BatchMessage)
        self.desk.done(page_slot(1))
        self.desk.flush()
        self.assertEqual(self.inbox.keys(), [])

    def test_expired_is_asked_again_then_direct(self):
        batch_id = self.submitted(1, 2)
        self.sdk.expire(batch_id, [self.cid(1)])
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.lost), (1, 1))
        self.queue(1)                                       # not billed: queued again
        self.assertEqual(self.book.failures(page_slot(1).subject), 1)
        self.assertTrue(any("expired" in n for n in self.desk.notes))
        self.sdk.expire(self.submitted(), None)
        self.desk.refresh()
        self.assertIs(self.ask(1), BatchGate.DIRECT, "after two failures: direct")
        self.assertEqual(self.state(1), "direkt")

    def test_k1_success_after_a_failure_clears_the_subject(self):
        self.sdk.expire(self.submitted(1), None)
        self.desk.refresh()
        self.queue(1)
        self.assertEqual(self.book.failures(page_slot(1).subject), 1)
        self.desk.submit("lesen", Decimal("0.1"))
        self.sdk.finish()
        self.desk.refresh()
        self.assertIsInstance(self.ask(1), BatchMessage)
        self.desk.done(page_slot(1))
        self.desk.flush()
        self.assertEqual(self.book.failures(page_slot(1).subject), 0)
        self.assertTrue(self.book.empty, "nothing keeps the gate active")

    def test_errored_line_is_lost(self):
        batch_id = self.submitted(1, 2)
        self.sdk.fail(batch_id, [self.cid(1)])
        self.sdk.finish()
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.lost), (1, 1))
        self.assertIn("invalid_request_error", self.inbox.get(self.cid(1))["fehler"])
        self.assertEqual(self.state(1), "neu")

    def test_k3_missing_line_is_compared_with_the_counts(self):
        batch_id = self.submitted(1, 2)
        self.sdk.omit(batch_id, [self.cid(2)])
        self.sdk.finish()
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.lost), (1, 1))
        self.assertEqual(self.inbox.get(self.cid(2))["art"], "expired")
        [note] = [n for n in result.notes if "ohne Ergebniszeile" in n]
        self.assertIn("Stand der API: processing 0, succeeded 2", note)

    def test_refusal_goes_direct_next_time(self):
        self.respond = lambda params: message("", stop_reason="refusal", category="cyber")
        self.submitted(1)
        self.sdk.finish()
        self.desk.refresh()
        answer = self.ask(1)
        self.assertEqual((answer.stop_reason, answer.stop_details.category), ("refusal", "cyber"))
        self.assertEqual(self.state(1), "direkt")
        self.assertIs(self.ask(1), BatchGate.DIRECT)
        self.desk.done(page_slot(1))
        self.desk.flush()
        self.assertFalse(self.book.is_direct(page_slot(1).subject))

    def test_w3_broken_fetch_waits_then_fetches_again(self):
        batch_id = self.submitted(1, 2, 3)
        self.sdk.fail(batch_id, [self.cid(1)])
        self.sdk.finish()
        self.sdk.break_results(batch_id, after=2)           # lines come newest first: page 3, page 2
        booked = []
        result = self.desk.refresh(on_result=lambda e, r, o: booked.append(r.key))
        self.assertEqual((result.fetched, result.open), (2, 1))
        self.assertTrue(any("nicht abgefragt" in n for n in result.notes))
        self.assertIn(self.cid(3), self.inbox.keys())
        self.assertEqual(self.state(3), "wartet", "files of an open entry do not count")
        self.waits(3)
        result = self.desk.refresh(on_result=lambda e, r, o: booked.append(r.key))
        self.assertEqual((result.fetched, result.lost, result.open), (2, 1, 0))
        self.assertEqual(sorted(booked), sorted([self.cid(3), self.cid(2)] * 2), "the caller makes it idempotent")
        self.assertEqual(self.book.failures(page_slot(1).subject), 0, "failures count when taken")
        self.queue(1)
        self.assertEqual(self.book.failures(page_slot(1).subject), 1)

    def test_n2_settle_leaves_answers_of_stages_the_run_cannot_ask(self):
        tie_break = BatchSlot("lesen:drittlesen:page1", "c", stage="drittlesen", ledger_key="page1")
        with self.assertRaises(BatchPendingError):
            self.desk.answer(tie_break, "Seite 1", page_params(1), True)
        self.desk.submit("lesen", Decimal("0.20"))
        self.sdk.finish()
        self.desk.refresh()
        self.assertEqual(self.desk.settle("lesen", ("pruefen", "lesen", "klaeren")), 0, "not thorough: kept")
        self.assertEqual(self.inbox.keys(), [tie_break.key])
        self.assertEqual(self.desk.settle("lesen", ("pruefen", "lesen", "klaeren", "drittlesen")), 1)

    def test_settle_removes_what_nobody_took(self):
        self.submitted(1, 2)
        self.sdk.finish()
        self.desk.refresh()
        self.ask(1)
        self.desk.done(page_slot(1))
        self.desk.flush()
        self.assertEqual(self.desk.settle("kopf", ("kopf",)), 0)
        self.assertEqual(self.desk.settle("lesen", ("lesen",)), 1)
        self.assertEqual(self.inbox.keys(), [])
        self.assertTrue(any("nicht mehr gebraucht" in n for n in self.desk.notes))


class BrokenEntryTest(DeskCase):
    def test_w2_error_in_one_entry_others_go_on(self):
        first = self.submitted(1)
        second = self.submitted(2)
        self.sdk.finish()
        retrieve = self.sdk.messages.batches.retrieve

        def flaky(batch_id):
            if batch_id == first:
                raise connection_error()
            return retrieve(batch_id)

        self.sdk.messages.batches.retrieve = flaky
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.open), (1, 1))
        self.assertTrue(any("B1" in n and "nicht abgefragt" in n for n in result.notes))
        self.assertEqual([e.id for e in self.book.entries()], [first])
        self.assertEqual(self.sdk.deleted, [second])

    def test_w2_404_frees_the_requests(self):
        batch_id = self.submitted(1)
        del self.sdk.batches[batch_id]                      # deleted in the Console
        result = self.desk.refresh()
        self.assertEqual((result.lost, result.open), (1, 0))
        self.assertEqual(self.book.entries(), [])
        self.assertTrue(any("404" in n for n in result.notes))
        self.queue(1)

    def test_w2_results_gone_free_the_requests(self):
        batch_id = self.submitted(1)
        self.sdk.finish()
        self.sdk.forget_results(batch_id)
        result = self.desk.refresh()
        self.assertEqual((result.lost, result.open), (1, 0))
        self.assertTrue(any("nicht mehr abrufbar" in n for n in result.notes))
        self.queue(1)

    def test_discard_cancels_and_frees(self):
        batch_id = self.submitted(1)
        with self.assertRaises(BatchError):
            self.desk.discard("B9")
        entry = self.desk.discard("B1")
        self.assertEqual(entry.id, batch_id)
        self.assertTrue(self.sdk.batches[batch_id].ended, "canceled at Anthropic")
        self.assertEqual(self.book.entries(), [])
        self.queue(1)

    def test_delete_failure_is_a_note(self):
        self.submitted(1, stage="kopf")
        self.sdk.finish()
        self.sdk.messages.batches.delete = mock.Mock(side_effect=connection_error())
        result = self.desk.refresh()
        self.assertEqual(result.fetched, 1)
        self.assertEqual(self.book.entries(), [])
        self.assertTrue(any("Löschen" in n for n in result.notes))


class UnclearSubmitTest(DeskCase):
    def unclear(self, n: int, created: bool) -> None:
        self.queue(n)
        self.sdk.fail_create(connection_error(), created=created)
        with self.assertRaises(BatchError) as caught:
            self.desk.submit("lesen", Decimal("0.10"))
        self.assertIn("unklar", str(caught.exception))
        entry = self.book.entries()[-1]
        self.assertEqual((entry.status, entry.id), (BatchEntry.UNCLEAR, ""))
        self.assertIn(entry, self.desk.submitted, "may be billed: counts against the budget")
        self.waits(n)                                       # never sent a second time while unclear

    def test_created_batch_is_adopted(self):
        self.unclear(1, created=True)
        result = self.desk.refresh()
        self.assertEqual(result.open, 1, "the candidate still runs")
        self.assertEqual(self.book.entries()[0].candidates, [self.sdk.last_batch_id()])
        self.sdk.finish()
        result = self.desk.refresh(on_result=lambda e, r, o: self.assertEqual(e.id, self.sdk.last_batch_id()))
        self.assertEqual((result.fetched, result.open), (1, 0))
        self.assertEqual(self.book.entries(), [])
        self.assertEqual(self.sdk.deleted, [self.sdk.last_batch_id()])
        self.assertIsInstance(self.ask(1), BatchMessage)
        self.assertEqual(len(self.sdk.created), 1)

    def test_b2_two_unclear_entries_both_adopted(self):
        self.unclear(1, created=True)
        self.unclear(2, created=True)
        self.sdk.finish()
        result = self.desk.refresh()
        self.assertEqual((result.fetched, result.open), (2, 0))
        self.assertEqual(self.book.entries(), [])
        self.assertEqual(self.book._book["fremd"], [], "neither batch is called foreign")
        self.assertEqual(sorted(self.sdk.deleted), sorted(i for i, _ in self.sdk.created))
        self.assertIsInstance(self.ask(1), BatchMessage)
        self.assertIsInstance(self.ask(2), BatchMessage)
        self.assertEqual(len(self.sdk.created), 2, "nothing sent twice")

    def test_n1_an_older_batch_of_the_same_subject_is_never_adopted(self):
        self.respond = lambda params: message(answer(titel="Erfunden-Alt"))
        self.unclear(1, created=True)
        old = self.sdk.last_batch_id()
        self.sdk.finish(old)
        self.desk.discard("B1")                             # unclear: no id, nothing canceled, the book forgets it
        self.desk = self.new_desk()
        self.queue(1, version="v2")                         # the same page asked anew, another compat
        self.sdk.fail_create(connection_error(), created=True)
        with self.assertRaises(BatchError):
            self.desk.submit("lesen", Decimal("0.10"))
        new = self.sdk.last_batch_id()
        self.desk.refresh()
        self.assertEqual(self.state(1, version="v2"), "wartet", "the old batch is not this entry's")
        self.assertIn(old, self.book.known_ids(), "foreign: remembered")
        self.assertNotIn(old, self.sdk.deleted, "and never touched")
        self.respond = lambda params: message(answer(titel="Erfunden-Neu"))
        self.sdk.finish(new)
        self.desk.refresh()
        self.assertEqual(self.state(1, version="v2"), "da")
        self.assertIn("Erfunden-Neu", json.dumps(self.inbox.get(self.cid(1))["nachricht"], ensure_ascii=False))
        self.assertEqual(self.sdk.deleted, [new], "the batch really created for the entry is fetched and deleted")
        self.assertEqual(self.book.entries(), [])

    def test_w4_many_newer_batches_and_a_clock_ahead(self):
        self.clock = lambda: dt.datetime.now() + dt.timedelta(minutes=30)
        self.unclear(1, created=True)
        self.sdk.add_foreign(60)
        self.sdk.finish()
        result = self.desk.refresh()
        self.assertEqual(result.fetched, 1)
        self.assertEqual(self.book.entries(), [])
        self.assertIsInstance(self.ask(1), BatchMessage)

    def test_batch_never_created_is_dropped_foreign_untouched(self):
        foreign = self.sdk.add_foreign()
        self.unclear(1, created=False)
        result = self.desk.refresh()
        self.assertEqual(self.book.entries(), [])
        self.assertIn(foreign, self.book.known_ids())
        self.assertEqual(self.sdk.deleted, [], "a foreign batch is never deleted")
        self.assertTrue(any("kam nie an" in n for n in result.notes))
        self.queue(1)                                       # free again

    def test_old_batches_are_no_candidates(self):
        self.unclear(1, created=False)
        self.book.entries()[0].submitted = "2099-01-01T00:00:00"
        self.sdk.add_foreign()
        self.desk.refresh()
        self.assertEqual(self.book.entries(), [])
        self.assertEqual(self.book.known_ids(), set(), "outside the window: not even looked at")
