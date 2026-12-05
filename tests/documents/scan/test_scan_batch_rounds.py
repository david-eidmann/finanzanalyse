"""'scan lauf --batch' over several rounds (review 2026-12-05): a page waits by its subject, not by the parameters
(B3: another --gruendlich, a changed edge - nothing is paid twice, the continue command names the options); the
ledger line of a fetched answer is written once, when it is fetched, never by the stage (W1); a fetched answer
nobody needs any more is removed after a run without a stop (settle); an answer taken but not stored stays in the
inbox (W7); the stage submits as soon as a batch part is full instead of holding every image (W5).
FakeBatchSdk behind a real ClaudeTranscriber, invented data, no network, no key."""
from decimal import Decimal
from unittest import mock

from documents.scan.test_scan_batch_reading import ScanBatchCase
from papierkram.documents.batch.message_batch_api import MessageBatchApi
from papierkram.documents.scan.ai.reading_run import ReadingRun
from papierkram.documents.scan.scan_batch import ScanBatch
from papierkram.documents.scan.scan_store import ScanStore


class BatchRoundsTest(ScanBatchCase):
    def inbox(self) -> list:
        return list(self.store().paths.batch_inbox.glob("*.json"))

    def test_b3_other_options_in_the_next_round_send_nothing_twice(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=3)
        first = self.run_lauf("--batch", "--gruendlich")
        self.assertIn("'papierkram scan lauf --bis seiten --batch --gruendlich' holt ab", first["angehalten"])
        data = self.run_lauf("--batch")                 # --gruendlich forgotten: another effort
        self.assertEqual(1, len(self.sdk.created), "the pages wait whatever the effort is now")
        self.assertEqual(3, data["lesen"]["anzahl"]["wartet_auf_batch"])
        data = self.run_lauf()                          # an immediate run: nothing direct either
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(3, data["lesen"]["anzahl"]["wartet_auf_batch"])
        self.assertIn("'papierkram scan lauf --bis seiten' holt ab", data["angehalten"])
        self.sdk.finish()
        data = self.run_lauf("--batch")
        self.assertEqual(3, data["lesen"]["anzahl"]["aus_batch"], "the answers fit: the effort is not in compat")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual([], self.sdk.direct)
        self.assertEqual(3, len(self.ledger()))
        self.assertIsNone(data["angehalten"])

    def test_b3_changed_edge_makes_the_answer_stale_and_asks_again(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b"\n[scan]\nkante = 1800\n")
        data = self.run_lauf("--batch")
        self.assertEqual(1, data["lesen"]["anzahl"]["wartet_auf_batch"], "the subject waits, the edge changed")
        self.assertEqual(1, len(self.sdk.created))
        self.sdk.finish()
        data = self.run_lauf("--batch")
        self.assertEqual(2, len(self.sdk.created), "an answer for another image is stale: asked again")
        self.assertTrue(any("passt nicht mehr" in n for n in data["batch"]["hinweise"]))
        self.assertEqual(1, len(self.ledger()), "the stale answer was paid and booked once")
        self.assertEqual([], self.inbox())

    def test_w7_answer_taken_but_not_stored_stays(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        self.sdk.finish()
        with mock.patch.object(ScanStore, "save_page", side_effect=KeyboardInterrupt):
            data = self.run_lauf("--batch", code=1)
        self.assertIn("Strg+C", data["angehalten"])
        self.assertEqual(1, len(self.inbox()), "taken without done: the inbox file stays")
        self.assertEqual(1, len(self.ledger()))
        data = self.run_lauf("--batch")
        self.assertEqual(1, data["lesen"]["anzahl"]["aus_batch"], "the next run takes it again")
        self.assertEqual(1, len(self.ledger()), "no second ledger line")
        self.assertEqual(1, len(self.sdk.created))
        self.assertEqual([], self.inbox())

    def test_settle_removes_what_nobody_needs(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        self.sdk.finish()
        with mock.patch.object(ReadingRun, "_confirm", side_effect=KeyboardInterrupt):
            self.run_lauf("--batch", code=1)        # stored, but not confirmed
        self.assertEqual(1, len(self.inbox()))
        data = self.run_lauf("--batch")
        self.assertNotIn("aus_batch", data["lesen"]["anzahl"], "the page is read: the answer is not needed")
        self.assertEqual([], self.inbox(), "settled after a run without a stop")
        self.assertTrue(any("nicht mehr gebraucht" in n for n in data["batch"]["hinweise"]))
        self.assertEqual(1, len(self.ledger()))

    def test_w5_submits_when_a_part_is_full(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=5)
        queued_at_submit = []
        submit = ScanBatch.submit

        def watched(batch, stage, estimate):
            queued_at_submit.append(batch.desk.queued)
            return submit(batch, stage, estimate)

        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 2), \
                mock.patch.object(ScanBatch, "submit", watched):
            data = self.run_lauf("--batch", "--parallel", "1")
        self.assertEqual([2, 2, 1], queued_at_submit, "never more than a part held in memory")
        self.assertEqual(3, len(self.sdk.created))
        self.assertEqual(5, data["lesen"]["anzahl"]["eingereicht"])
        self.assertEqual(5, data["batch"]["wartend"])
        self.assertEqual(sum(len(body) for _, body in self.sdk.created), 5)

    def test_w5_parallel_calls_drain_before_the_submit(self):
        """with several calls in flight none is started once a part is full: each part carries exactly the
        estimate of its requests, so the budget counts all of them"""
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=7)
        sizes = []
        submit = ScanBatch.submit

        def watched(batch, stage, estimate):
            sizes.append(batch.desk.queued)
            return submit(batch, stage, estimate)

        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 3), \
                mock.patch.object(ScanBatch, "submit", watched):
            data = self.run_lauf("--batch", "--parallel", "4")
        self.assertEqual(7, sum(sizes))
        self.assertTrue(all(n <= 3 + 3 for n in sizes), sizes)     # a part, plus what was in flight
        self.assertEqual(Decimal(data["lesen"]["batch_vorgemerkt_usd"]), Decimal(data["batch"]["zugesagt_usd"]))
