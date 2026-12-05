"""The gates of 'scan lauf' hold on the batch path exactly as on the direct one: the same invented feed set goes through
ALL stages twice, in two separate data dirs - once immediate ('scan lauf'), once over batches ('scan lauf --batch
--warten', a fake sleep ends every batch; --batch covers reading, grouping and headers) - on SDK level (FakeBatchSdk behind real ClaudeTranscribers,
seam TranscriberFactory.create; only the reading's page images are stand-ins naming their raw feed and page).
The set: a normal feed whose text names a protected [pseudonym] person, a feed under lokal/, a feed with a private
name and one with a bank name in the file name (blocked), a page whose transcript trips the bank rule before the
header call, a page naming someone of the private name list (no header call while familiengespraeche_zur_api is
off), another normal one. Checked: the requests the batch path gives out (batches + direct) are the immediate
run's requests (fingerprint RequestKey.of without transport options), the grouping asked as often as immediately
(nothing is filed while a batch is open); no page of a blocked feed in any request;
the protected name never in clear text in a request, but in fenster/, koepfe/ and the filed companion file; no
header call for the bank paper and the family paper; the same archive in the end and the ledger at half price;
no fallbacks/betas/stream in a batch request. The same with --gruendlich (other effort, the tie-break stage
'drittlesen' where the readings disagree). Invented data, no network, no key."""
import base64
import json
import re
from decimal import Decimal
from pathlib import Path
from unittest import mock

from documents.scan.ai.fake_scan_client import FakeScanClient
from documents.scan.grouping.fake_grouping_model import answer as grouping_answer, by_letter
from documents.scan.scan_spine_case import FakeAnalyser, ScanSpineCase
from documents.transcription.fake_batch_sdk import NOT_IN_BATCH, FakeBatchSdk
from documents.transcription.fake_sdk_client import answer as header_answer, message
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.document_store import DocumentStore
from papierkram.documents.batch.request_key import RequestKey
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.scan.ai.check_prompt import CheckPrompt
from papierkram.documents.scan.ai.reading_run import ReadingRun
from papierkram.documents.scan.ai.tie_break_prompt import TieBreakPrompt
from papierkram.documents.scan.ai.verify_prompt import VerifyPrompt
from papierkram.documents.scan.scan_batch import ScanBatch
from papierkram.documents.scan.scan_store import ScanStore
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.local_transcriber import LocalTranscriber
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory

FAKE_LOCAL = mock.patch("papierkram.documents.scan.local.local_analysis.LocalAnalysis", FakeAnalyser)
BATCH_INIT = ScanBatch.__init__
MODEL = "claude-opus-5-5"
PROTECTED = "Konrad"
STATEMENT = "Kontoauszug Nr. 3 Konto-Nr. 4711 Endsaldo 5,00 EUR"
FAMILY = "Anmeldung für Beispielkind Muster, Kita Sonnenschein"
# feed file (below the quick inbox) -> (pages, seed, transcript); None: blocked, never read
FEEDS = {
    "Scan2026-01-05_100000.pdf": (2, 0, f"Rechnung an Herrn {PROTECTED} Beispielmann, 12,50 EUR"),
    "lokal/Scan2026-01-05_101000.pdf": (1, 1, None),
    "Scan2026-01-05_Tom.pdf": (1, 2, None),
    "Scan2026-01-05_Kontoauszug_3.pdf": (1, 3, None),
    "Scan2026-01-05_102000.pdf": (1, 4, STATEMENT),
    "Scan2026-01-05_103000.pdf": (1, 5, FAMILY),
    "Scan2026-01-05_104000.pdf": (1, 6, "Rechnung Beispiel AG 30,00 EUR"),
}
DISPUTED = "Scan2026-01-05_104000.pdf"     # with self.disputed: read 'mittel', the verification reads another sum
SETTINGS = ('\n[privat]\nnur_lokal = ["Tom", "Beispielkind"]\nfamilienname = "Muster"\n'
            f'\n[pseudonym]\npersonen = ["{PROTECTED}"]\n')


class StandInRenderer:
    """the reading's page images: bytes naming the raw feed and page (the fake account reads them back)"""

    def jpeg(self, pdf_path, page_no, long_edge, rotation=0, quality=85) -> bytes:
        return f"SEITE {Path(pdf_path).name} {page_no}".encode()

    def jpeg_band(self, pdf_path, page_no, long_edge, rotation, top, bottom, quality=85) -> bytes:
        return f"SEITE {Path(pdf_path).name} {page_no} {top}-{bottom}".encode()

    def close(self) -> None:
        pass


class BatchGatesTest(ScanSpineCase):
    def setUp(self):
        super().setUp()
        self.sdk: FakeBatchSdk | None = None
        self.pages_seen: list[str] = []         # 'feed name' of every page image the account was sent
        self.disputed = False                   # DISPUTED gets a second reading and (--gruendlich) a tie-break

    # --- the fake account -----------------------------------------------------------------------------------------
    def respond(self, params: dict):
        content = params["messages"][0]["content"]
        images = [b for b in content if b.get("type") == "image"]
        texts = [b["text"] for b in content if b.get("type") == "text"]
        system = params["system"][0]["text"] if isinstance(params["system"], list) else params["system"]
        person = re.search(r"Herrn (\[PERSON-\d+\])", " ".join(texts))     # the model names what it saw
        if any("Angebotene Seiten" in t for t in texts):
            offered = texts[0].split("Angebotene Seiten", 1)[1].split(": ", 1)[1].split("\n", 1)[0].split(", ")
            documents = by_letter(offered, lambda ref: ref.split(".")[0])
            if person:
                documents[0]["begruendung"] = f"Schreiben an Herrn {person.group(1)}"
            data = grouping_answer(documents)
            return message(data, model=MODEL, input_tokens=20_000, output_tokens=2_000)
        if images:
            name = self.feed_of(images[0])
            self.pages_seen.append(name)
            if system == CheckPrompt.SYSTEM:
                return message(FakeScanClient.check(), model=MODEL, input_tokens=5_000, output_tokens=200)
            if system == TieBreakPrompt.system_text():
                return message(FakeScanClient.tie_break((1, "gelesen", "30,00")), model=MODEL, input_tokens=9_000,
                               output_tokens=400)
            transcript = FEEDS[name][2] or "GESPERRT GELESEN"
            fields = {}
            if self.disputed and name == DISPUTED:
                fields["lesbarkeit"] = "mittel"
                if system.startswith(VerifyPrompt.PURPOSE):
                    transcript = transcript.replace("30,00", "80,00")
            return message(FakeScanClient.page(transkript=transcript, absender="Beispiel GmbH", **fields), model=MODEL,
                           input_tokens=8_000, output_tokens=1_500)
        title = f"Rechnung an Herrn {person.group(1)}" if person else "Beispielschreiben"
        data = header_answer(titel=title, absender="Beispiel GmbH", referenzen=[], tags=["rechnung"])
        del data["transkript"]
        return message(data, model=MODEL, input_tokens=4_000, output_tokens=300)

    def feed_of(self, block: dict) -> str:
        """the FEEDS key of the page an image block shows"""
        _, raw, _ = base64.b64decode(block["source"]["data"]).decode().split(" ", 2)
        feed = next(f for f in ScanStore(self.data).feeds() if f.file == raw)
        return next(k for k in FEEDS if k.rsplit("/", 1)[-1] == feed.name)

    def transcriber(self, ctx, model=None, local=False):
        if local:
            return LocalTranscriber()
        return ClaudeTranscriber(self.sdk, model or MODEL, pseudonymiser=Pseudonymiser.from_config(ctx.config))

    # --- one archive ----------------------------------------------------------------------------------------------
    def archive(self, name: str) -> None:
        """a fresh data dir with the settings and the feed set in its quick inbox (self.data/self.quick point there)"""
        self.data = self.tmp / name
        code, _, err = self.cli("init")
        self.assertEqual(0, code, err)
        self.quick = self.tmp / f"schnell_{name}"
        self.quick.mkdir()
        folder = str(self.quick).replace("\\", "/")
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + f'\n[eingang]\nordner = "{folder}"\n{SETTINGS}'.encode())
        for path, (pages, seed, _) in FEEDS.items():
            target = self.quick / path
            target.parent.mkdir(parents=True, exist_ok=True)
            self.feed(target.parent, target.name, pages=pages, seed=seed)
        self.sdk = FakeBatchSdk(self.respond)
        self.pages_seen = []

    def lauf_all(self, *argv) -> dict:
        sdk = self.sdk

        def init(batch, *args, **kwargs):
            kwargs["sleep"] = lambda seconds: sdk.finish()
            BATCH_INIT(batch, *args, **kwargs)

        with FAKE_LOCAL, mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber), \
                mock.patch.object(ReadingRun, "_renderer", lambda run: StandInRenderer()), \
                mock.patch.object(ScanBatch, "__init__", init):
            return self.lauf(*argv)

    def outcome(self, data: dict) -> dict:
        """what both ways must agree on (the ledger without the grouping: test_grouping_asked_once)"""
        docs = sorted(DocumentStore(DataDir(self.data)).documents(), key=lambda d: d.index_path)
        return {"bilanz": data["bilanz"], "abgelegt": data["abgelegt"], "dokumente": len(docs),
                "titel": sorted(d.header.titel or "" for d in docs),
                "gesperrt": sorted(s["datei"].rsplit("/", 1)[-1] for s in data["stapel"] if s["gesperrt"]),
                "aufrufe": sorted(self.calls(ScanStore(self.data).ledger.entries(), grouping=False))}

    @staticmethod
    def calls(ledger: list[dict], grouping: bool) -> list[tuple]:
        return [(e["stufe"], e["usage"]["input_tokens"], e["usage"]["output_tokens"]) for e in ledger
                if e["stufe"].startswith("ordnen") == grouping]

    @staticmethod
    def fingerprints(requests) -> list[str]:
        return sorted(RequestKey.of(p) for p in requests)

    @staticmethod
    def is_grouping(params: dict) -> bool:
        return "Angebotene Seiten" in json.dumps(params["messages"], ensure_ascii=False)

    @classmethod
    def is_header(cls, params: dict) -> bool:
        content = params["messages"][0]["content"]
        return not any(b.get("type") == "image" for b in content) and not cls.is_grouping(params)

    def both_ways(self, *extra: str) -> dict:
        """the feed set immediate and over batches (extra: options of both runs): what each way sent and left
        behind"""
        self.archive("sofort")
        immediate = self.lauf_all(*extra)
        self.assertIsNone(immediate["angehalten"], immediate["angehalten"])
        self.assertEqual([], self.sdk.created)
        now = {"sent": list(self.sdk.direct), "seen": sorted(self.pages_seen), "outcome": self.outcome(immediate),
               "ledger": ScanStore(self.data).ledger.entries()}
        self.archive("batch")
        batched = self.lauf_all("--batch", "--warten", *extra)
        self.assertIsNone(batched["angehalten"], batched["angehalten"])
        in_batches = [params for _, body in self.sdk.created for params in body.values()]
        later = {"sent": in_batches + list(self.sdk.direct), "in_batches": in_batches, "seen": sorted(self.pages_seen),
                 "outcome": self.outcome(batched), "ledger": ScanStore(self.data).ledger.entries()}
        return {"now": now, "batch": later}

    # --- the tests ------------------------------------------------------------------------------------------------
    def test_batch_path_sends_what_the_immediate_run_sends(self):
        ways = self.both_ways()
        now, batch = ways["now"], ways["batch"]
        self.assertEqual([], self.sdk.direct, "everything went through batches")
        self.assertGreaterEqual(len(self.sdk.created), 3, "reading, grouping and headers in rounds")

        # (1) the same requests, (6) none with transport options of the direct path
        self.assertEqual(self.fingerprints(now["sent"]), self.fingerprints(batch["sent"]))
        self.assertTrue([p for p in batch["sent"] if self.is_grouping(p)])
        for params in batch["in_batches"]:
            self.assertFalse(set(NOT_IN_BATCH) & set(params), params.keys())
        # (2) no page of a blocked feed was ever shown
        blocked = {k for k, v in FEEDS.items() if v[2] is None}
        self.assertFalse(blocked & set(now["seen"] + batch["seen"]))
        self.assertEqual(now["seen"], batch["seen"])
        # (3) the protected name only as a placeholder in the text calls, in clear text in the local files
        texts = [json.dumps(p, ensure_ascii=False) for p in now["sent"] + batch["sent"]
                 if self.is_header(p) or self.is_grouping(p)]
        self.assertTrue(texts)
        self.assertFalse([t for t in texts if PROTECTED in t])
        self.assertTrue(any("[PERSON-" in t for t in texts))
        paths = ScanStore(self.data).paths
        for folder in (paths.windows, paths.headers):
            self.assertIn(PROTECTED, "".join(p.read_text(encoding="utf-8") for p in folder.glob("*.json")), folder)
        companions = "".join(p.read_text(encoding="utf-8") for p in (self.data / "dokumente").rglob("*.md"))
        self.assertIn(PROTECTED, companions)
        # (4) no header call for the bank paper and the family paper, either way
        headers = [json.dumps(p, ensure_ascii=False) for p in now["sent"] + batch["sent"] if self.is_header(p)]
        self.assertEqual(4, len(headers), "two documents with a header call, each way")
        for secret in ("Kontoauszug", "Endsaldo", "Beispielkind", "Sonnenschein"):
            self.assertFalse([h for h in headers if secret in h], secret)
        # (5) the same archive, the ledger at the batch price
        self.assertEqual(now["outcome"], batch["outcome"])
        self.assertTrue(all(e.get("batch") for e in batch["ledger"]))
        self.assertFalse(any(e.get("batch") for e in now["ledger"]))
        same_now = [e for e in now["ledger"] if not e["stufe"].startswith("ordnen")]
        same_batch = [e for e in batch["ledger"] if not e["stufe"].startswith("ordnen")]
        total_now = sum(Decimal(e["usd"]) for e in same_now)
        total_batch = sum(Decimal(e["usd"]) for e in same_batch)
        self.assertLessEqual(abs(total_now / 2 - total_batch), Decimal("0.00001") * len(same_batch))

    def test_thorough_sends_the_same_with_a_tie_break(self):
        """--gruendlich: the reading at another effort, the second reading and the tie-break ('drittlesen') of a
        disputed sum - the batch path sends exactly the immediate run's requests over all stages"""
        self.disputed = True
        ways = self.both_ways("--gruendlich")
        now, batch = ways["now"], ways["batch"]
        self.assertEqual([], self.sdk.direct, "everything went through batches")
        self.assertEqual(self.fingerprints(now["sent"]), self.fingerprints(batch["sent"]))
        tie_breaks = [p for p in batch["in_batches"] if p["system"][0]["text"] == TieBreakPrompt.system_text()]
        verifications = [p for p in batch["in_batches"] if p["system"][0]["text"].startswith(VerifyPrompt.PURPOSE)]
        self.assertEqual(1, len(tie_breaks), "the disputed sum went to the tie-break through a batch")
        self.assertEqual(1, len(verifications))
        self.assertEqual(now["outcome"], batch["outcome"])
        stages = sorted(e["stufe"] for e in batch["ledger"] if not e["stufe"].startswith("ordnen"))
        self.assertIn("drittlesen", stages)
        self.assertTrue(all(e.get("batch") for e in batch["ledger"]))

    def lauf_once(self, *argv) -> dict:
        """one run up to the pages that never waits (the batches end only by self.sdk.finish())"""
        def init(batch, *args, **kwargs):
            kwargs["sleep"] = lambda seconds: None
            BATCH_INIT(batch, *args, **kwargs)

        with FAKE_LOCAL, mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber),                 mock.patch.object(ReadingRun, "_renderer", lambda run: StandInRenderer()),                 mock.patch.object(ScanBatch, "__init__", init):
            return self.lauf("--bis", "seiten", *argv)

    def test_n2_a_fetched_tie_break_survives_a_run_without_gruendlich(self):
        """a run without --gruendlich could never ask for the tie-break: it leaves its fetched, paid answer for the
        next --gruendlich run instead of settling it away (which would pay it twice)"""
        def tie_breaks() -> int:
            return sum(1 for _, body in self.sdk.created for p in body.values()
                       if p["system"][0]["text"] == TieBreakPrompt.system_text())

        self.disputed = True
        self.archive("x")
        for _ in range(6):
            self.lauf_once("--batch", "--gruendlich")
            if tie_breaks():
                break
            self.sdk.finish()
        self.assertEqual(1, tie_breaks())
        self.sdk.finish()
        self.lauf_once("--batch")                            # --gruendlich forgotten: fetches the tie-break
        self.lauf_once("--batch", "--gruendlich")
        self.assertEqual(1, tie_breaks(), "the fetched tie-break is taken, not asked again")
        ledger = [e for e in ScanStore(self.data).ledger.entries() if e["stufe"] == "drittlesen"]
        self.assertEqual(1, len(ledger), "paid once")

    def test_grouping_asked_once(self):
        """while the header batch runs nothing is filed (ScanRun.FREE_WHILE_WAITING): an early filing would change the
        marks of the grouping's window and make the next round pay the grouping of the same pile again"""
        ways = self.both_ways()
        self.assertEqual(self.fingerprints(ways["now"]["sent"]), self.fingerprints(ways["batch"]["sent"]))
        self.assertEqual(self.calls(ways["now"]["ledger"], grouping=True),
                         self.calls(ways["batch"]["ledger"], grouping=True))

    def test_nothing_is_filed_while_the_header_batch_waits(self):
        self.archive("runden")
        archive = DocumentStore(DataDir(self.data))
        for _ in range(4):
            data = self.lauf_all("--batch")
            if "Stufe 'kopf'" in (data["angehalten"] or ""):
                break
            self.assertEqual([], list(archive.documents()), "nothing filed while a batch waits")
            self.sdk.finish()
        self.assertIn("Stufe 'kopf'", data["angehalten"] or "")
        self.assertEqual([], list(archive.documents()),
                         "no document with a local header, no blocked feed filed while the headers wait")
        self.assertEqual(["ablegen", "bereich"], [s for s in data["ausgelassen"] if s in ("ablegen", "bereich")])
        self.assertIn("pruefseite", data["schritte"])
        self.sdk.finish()
        data = self.lauf_all("--batch")
        self.assertIsNone(data["angehalten"], data["angehalten"])
        self.assertEqual(7, len(list(archive.documents())), "after fetching everything is filed at once")
