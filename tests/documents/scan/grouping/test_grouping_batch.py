"""The grouping over the Message Batches API ('scan lauf --batch' - one switch for reading, grouping and headers): round 1
queues the first window of every pile in one batch and sends nothing direct, the plan is not rewritten; a run while
the batch runs submits nothing new; after the batch ended the answers land in scan/fenster/, the ledger line of each
answer was written when it was fetched (usage marked batch, batch price) and the stage writes none; the next window is
queued, and the round after it writes the plan. The submitted text is masked, the cache holds the real text.
The identity of a call is its subject (the window's first page, the clarification's first page), not its
parameters: another model between the rounds, or a page image rendered anew, never sends a window or clarification
twice; another term list makes a fetched answer stale (asked again); a fetched answer nobody takes any more is
settled away with a note. Immediately and over batches the grouping sends the same requests (windows and
clarifications, masked the same way). An expired request is queued again.
FakeBatchSdk behind a real ClaudeTranscriber (seam TranscriberFactory.create), invented data, no network."""
import itertools
import json
import re
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import anthropic

from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import message, status_error
from papierkram.core.config import Config
from papierkram.documents.batch.batch_book import BatchBook
from papierkram.documents.batch.request_key import RequestKey
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.scan.grouping.grouping_stage import GroupingStage
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.local.page_renderer import PageRenderer
from papierkram.documents.scan.scan_ledger import ScanLedger
from papierkram.documents.scan.scan_paths import ScanPaths
from papierkram.documents.scan.scan_run_context import ScanRunContext
from papierkram.documents.scan.scan_run_options import ScanRunOptions
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.errors import TranscriptionError
from papierkram.documents.transcription.model_catalog import ModelCatalog
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory

from .fake_grouping_model import by_letter, answer
from .fake_places import letter, stack

MODEL = "claude-opus-5-5"
OTHER_MODEL = "claude-sonnet-5-5"
SETTINGS = {"pseudonym": {"personen": ["Konrad"]}, "privat": {"familienname": "Beispielmann"}}
SECRET = "Beispielmann"


def pages(sender, n, text=""):
    return [letter(sender, f"Brief {sender}", seite=i, total=n, text=text and f"{text} Seite {i}")
            for i in range(1, n + 1)]


def pile_c():
    return pages("C", 2, text="Schreiben an Herrn Konrad Beispielmann")


def has_images(params: dict) -> bool:
    return any(block["type"] == "image" for block in params["messages"][0]["content"])


class GroupingBatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config = Config.from_dict(SETTINGS)
        self.unsure = False                  # pile C's window answer 'niedrig' -> a clarification with images
        self.jpeg = lambda *args, **kwargs: b"\xff\xd8 Seite"
        self.fresh("eins")
        # pile 1: 45 pages (two windows of 40 with carry-over), pile 2: a short one naming a protected person
        self.use(stack(pages("A", 20) + pages("B", 25), ["trenner:V1:Ordner"], pile_c()))
        patch = mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber)
        patch.start()
        self.addCleanup(patch.stop)
        render = mock.patch.object(PageRenderer, "jpeg", side_effect=lambda *a, **k: self.jpeg(*a, **k))
        render.start()
        self.addCleanup(render.stop)

    def fresh(self, name: str) -> None:
        """an archive of its own with a new fake SDK"""
        self.root = Path(self.tmp.name) / name
        self.root.mkdir()
        self.sdk = FakeBatchSdk(self.respond)
        self.paths = ScanPaths(self.root)
        self.ledger = ScanLedger(self.paths)
        self.store = SimpleNamespace(places=lambda: self.places, paths=self.paths, ledger=self.ledger,
                                     raw_path=lambda feed: self.root / "x.pdf")
        self.settings = SimpleNamespace(group_model=MODEL, clarify_model=MODEL, separator_side="danach")

    def use(self, places) -> None:
        self.places = places
        self.sender = {p.ref: p.record.reading.answer["absender"] for p in places if p.record.reading}

    def transcriber(self, ctx, model, local):
        if local:
            return LocalTranscriber()
        return ClaudeTranscriber(self.sdk, model or MODEL, pseudonymiser=Pseudonymiser.from_config(self.config))

    def respond(self, params):
        text = params["messages"][0]["content"][0]["text"]
        offered = re.search(r"Angebotene Seiten \(\d+\): (.*)", text).group(1).split(", ")
        documents = by_letter(offered, self.sender.get)
        person = re.search(r"Herrn (\[[A-Z]+-\d+\] \[[A-Z]+-\d+\])", text)
        if person:                         # the model names what it saw: the placeholders
            documents[0]["begruendung"] = f"Schreiben an {person.group(1)}"
        if self.unsure and not has_images(params):
            for d in documents:
                if d["titel"] == "C":
                    d["sicherheit"] = "niedrig"
        return message(answer(documents), model=MODEL, input_tokens=20000, output_tokens=2000)

    def run_stage(self, batch: bool = True, budget="10"):
        options = ScanRunOptions(budget=Decimal(budget), batch=batch)
        rc = ScanRunContext(SimpleNamespace(config=self.config), self.store, self.settings, options)
        rc.batch.refresh()                  # what ScanRun does before the stages
        report = SimpleNamespace(cost=Decimal(0), direct_cost=Decimal(0), stage_reports={}, stopped=None,
                                 failed=False, notes=[])
        GroupingStage(rc).run(report)
        return report, rc

    def batch_bodies(self) -> list[dict]:
        return [body for _, body in self.sdk.created]

    def rows(self, stage: str = "ordnen") -> list[dict]:
        return [e for e in self.ledger.entries() if e["stufe"] == stage]

    def inbox(self) -> list[Path]:
        return list(self.paths.batch_inbox.glob("*.json"))

    def test_rounds_one_window_per_pile_then_the_plan(self):
        report, rc = self.run_stage()
        self.assertEqual(self.sdk.direct, [], "nothing goes direct")
        [body] = self.batch_bodies()
        self.assertEqual(len(body), 2, "the first window of each pile in one batch")
        self.assertFalse(self.paths.plan_file.exists(), "no plan from a half grouping")
        self.assertTrue(report.stopped.startswith("wartet auf Batch"), report.stopped)
        self.assertFalse(report.failed)
        stage = report.stage_reports["ordnen"].to_dict()
        self.assertEqual(stage["batch"]["eingereicht"], 2)
        self.assertGreater(rc.batch.committed, 0)
        sent = json.dumps(body, ensure_ascii=False)
        self.assertNotIn(SECRET, sent)
        self.assertNotIn("Konrad", sent)
        self.assertRegex(sent, r"\[NACHNAME-\d+\]")

        again, _ = self.run_stage()            # the batch still runs
        self.assertEqual(len(self.sdk.created), 1, "nothing submitted twice")
        self.assertEqual(again.stage_reports["ordnen"].to_dict()["batch"]["wartet"], 2)
        self.assertTrue(again.stopped.startswith("wartet auf Batch"))

        self.sdk.finish()
        self.run_stage()
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 2)
        self.assertEqual(len(self.batch_bodies()[1]), 1, "pile 1's second window, pile 2 is done")
        self.assertFalse(self.paths.plan_file.exists())
        rows = self.rows()
        self.assertEqual(len(rows), 2, "one line per fetched answer - the stage writes none")
        self.assertTrue(all(e["usage"].get("batch") and e.get("batch_id") for e in rows), rows)
        windows = list(self.paths.windows.glob("*.json"))
        self.assertEqual(len(windows), 2)
        cached = "".join(p.read_text(encoding="utf-8") for p in windows)
        self.assertIn(SECRET, cached, "the cache holds the real text")
        self.assertEqual(self.inbox(), [], "stored answers leave the inbox")

        self.sdk.finish()
        third, _ = self.run_stage()
        self.assertIsNone(third.stopped)
        self.assertEqual(self.sdk.direct, [])
        plan = ScanPlan.load(self.paths.plan_file)
        self.assertEqual(sorted(d.title for d in plan.documents), ["A", "B", "C"])
        rows = self.rows()
        self.assertEqual(len(rows), 3)
        self.assertEqual(Decimal(rows[0]["usd"]), ModelCatalog.cost(MODEL, 20000, 2000, batch=True), "batch price")
        self.assertEqual(self.inbox(), [])

    def test_an_open_batch_is_waited_for_also_without_the_switch(self):
        self.run_stage()
        report, _ = self.run_stage(batch=False)                # an immediate run
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.sdk.direct, [], "what waits in a batch is never sent direct")
        self.assertTrue(report.stopped.startswith("wartet auf Batch"))

    def test_an_expired_request_is_queued_again(self):
        self.run_stage()
        first = self.sdk.last_batch_id()
        self.sdk.expire(first)
        report, _ = self.run_stage()
        self.assertEqual(len(self.sdk.created), 2)
        self.assertEqual(FakeBatchSdk.requests(self.batch_bodies()[1]), FakeBatchSdk.requests(self.batch_bodies()[0]),
                         "the same requests again")
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual([e for e in self.ledger.entries()], [], "an expired request is not billed")
        self.assertTrue(report.stopped.startswith("wartet auf Batch"))

    def test_b3_another_model_between_the_rounds_sends_nothing_twice(self):
        self.run_stage()
        self.settings.group_model = OTHER_MODEL          # settings.toml changed while the batch runs
        report, _ = self.run_stage()
        self.assertEqual(len(self.sdk.created), 1, "the windows wait, whatever the model now")
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(report.stage_reports["ordnen"].to_dict()["batch"]["wartet"], 2)
        self.sdk.finish()
        second, _ = self.run_stage(batch=False)          # fetched in an immediate run with the other model
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(len(self.sdk.direct), 1, "only pile 1's second window, which was never asked")
        self.assertEqual(self.sdk.direct[0]["model"], OTHER_MODEL)
        self.assertIsNone(second.stopped)
        self.assertEqual(len(self.rows()), 3, "two lines when fetched, one for the direct call")
        self.assertEqual(sum(1 for e in self.rows() if e["usage"].get("batch")), 2)
        self.assertEqual(self.inbox(), [])
        self.assertEqual(sorted(d.title for d in ScanPlan.load(self.paths.plan_file).documents), ["A", "B", "C"])

    def test_b3_another_term_list_makes_the_fetched_answer_stale(self):
        self.run_stage()
        self.sdk.finish()
        self.config = Config.from_dict({**SETTINGS, "pseudonym": {"personen": ["Konrad", "Schreiben"]}})
        _, rc = self.run_stage()
        self.assertEqual(self.sdk.direct, [])
        [_, second] = self.batch_bodies()
        self.assertEqual(len(second), 2, "pile 1's second window, and pile 2 asked again")
        self.assertTrue(any("passt nicht mehr" in n for n in rc.batch.desk.notes), rc.batch.desk.notes)
        self.assertEqual(len(self.rows()), 2, "the stale answer was paid and booked once, nothing more")
        self.assertEqual(self.inbox(), [], "the stale answer left the inbox")

    def test_an_answer_nobody_takes_is_settled_with_a_note(self):
        self.run_stage()
        self.sdk.finish()
        self.use(stack(pile_c(), first_feed=3))          # pile 1 is gone (e.g. its scans removed)
        report, rc = self.run_stage()
        self.assertIsNone(report.stopped)
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.sdk.created), 1)
        self.assertEqual(self.inbox(), [], "the answer for pile 1 is settled")
        self.assertTrue(any("nicht mehr gebraucht" in n for n in rc.batch.desk.notes), rc.batch.desk.notes)
        self.assertEqual(len(self.rows()), 2, "both were booked when fetched")
        self.assertEqual([d.title for d in ScanPlan.load(self.paths.plan_file).documents], ["C"])

    def test_d_a_failing_pile_still_submits_what_other_piles_queued(self):
        """pile C goes direct (a refusal before) and its call fails: the window pile 1 queued this round is
        submitted anyway - the next round has it, not a round lost"""
        first_c = next(p for p in self.places if self.sender.get(p.ref) == "C")
        BatchBook(self.paths.batch_file).mark_direct(f"ordnen:{first_c.record.hash}")
        respond = self.respond

        def failing(params):
            if re.search(r"\[[A-Z]+-\d+\]", json.dumps(params)):        # pile C names a masked person
                raise status_error(anthropic.BadRequestError, 400, "erfunden ungültig")
            return respond(params)

        self.sdk.respond = failing
        with self.assertRaises(TranscriptionError):
            self.run_stage()
        [body] = self.batch_bodies()
        self.assertEqual(1, len(body), "pile 1's window was submitted")

    def test_the_clarification_does_not_hang_on_the_image_bytes(self):
        self.use(stack(pile_c()))
        self.unsure = True
        counter = itertools.count()
        self.jpeg = lambda *a, **k: b"\xff\xd8 Bild " + str(next(counter)).encode()   # every rendering differs
        self.run_stage()
        self.sdk.finish()
        report, _ = self.run_stage()                    # the window is taken, the clarification queued
        self.assertTrue(report.stopped.startswith("wartet auf Batch"), report.stopped)
        [_, clarification] = self.batch_bodies()
        self.assertEqual(len(clarification), 1)
        self.assertTrue(has_images(next(iter(clarification.values()))))
        again, _ = self.run_stage()                     # rendered anew while the batch runs: still waits
        self.assertEqual(len(self.sdk.created), 2)
        self.assertEqual(again.stage_reports["ordnen"].to_dict()["batch"]["wartet"], 1)
        self.sdk.finish()
        third, _ = self.run_stage()                     # and rendered anew once more: the fetched answer is taken
        self.assertIsNone(third.stopped)
        self.assertEqual(len(self.sdk.created), 2)
        self.assertEqual(self.sdk.direct, [])
        self.assertEqual(len(self.rows("ordnen_klaeren")), 1)
        self.assertEqual(self.inbox(), [])
        [document] = ScanPlan.load(self.paths.plan_file).documents
        self.assertEqual(document.confidence, "hoch")

    def test_immediately_and_over_batches_the_same_requests(self):
        """windows and clarifications, masked the same way: the batch path asks exactly what the immediate one asks"""
        self.unsure = True
        report, _ = self.run_stage(batch=False)
        self.assertIsNone(report.stopped)
        now = list(self.sdk.direct)
        self.assertEqual(self.sdk.created, [])
        self.assertTrue([p for p in now if has_images(p)], "a clarification with images is part of the set")
        self.fresh("zwei")
        for _ in range(6):
            report, _ = self.run_stage()
            if report.stopped is None:
                break
            self.sdk.finish()
        self.assertIsNone(report.stopped)
        self.assertEqual(self.sdk.direct, [])
        batched = [params for body in self.batch_bodies() for params in body.values()]
        self.assertEqual(sorted(RequestKey.of(p) for p in now), sorted(RequestKey.of(p) for p in batched))
        texts = [json.dumps(p, ensure_ascii=False) for p in now + batched if not has_images(p)]
        self.assertTrue(texts)
        self.assertFalse([t for t in texts if SECRET in t], "every text-only call masked, either way")


if __name__ == "__main__":
    unittest.main()
