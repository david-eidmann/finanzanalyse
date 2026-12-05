"""A batch desk on a temporary book and inbox, its API on FakeBatchSdk through a real ClaudeTranscriber (error
translation, scrubber) - no network, no key, invented requests. Page n is the subject 'lesen:lesen:page<n>';
its compat is built from a version text (another version: a stale answer)."""
import datetime as dt

from documents.transcription.fake_batch_sdk import FakeBatchSdk
from documents.transcription.fake_sdk_client import answer, message
from papierkram.documents.batch.batch_book import BatchBook
from papierkram.documents.batch.batch_desk import BatchDesk
from papierkram.documents.batch.batch_inbox import BatchInbox
from papierkram.documents.batch.batch_slot import BatchSlot
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from support.scratch_dirs import TempDirTestCase

MODEL = "claude-sonnet-5-5"


def page_params(n: int, effort: str = "medium") -> dict:
    """the shape of a gated call: text only, with the transport options of the refusal fallback"""
    return {"model": MODEL, "max_tokens": 500,
            "system": [{"type": "text", "text": "Lies die Seite.", "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": [{"type": "text", "text": f"Seite {n}: erfundener Text"}]}],
            "output_config": {"effort": effort},
            "betas": [ClaudeTranscriber.FALLBACK_BETA], "fallbacks": "default"}


def page_slot(n: int, version: str = "v1") -> BatchSlot:
    return BatchSlot(f"lesen:lesen:page{n}", BatchSlot.digest("lesen", version, n), stage="lesen",
                     ledger_key=f"page{n}")


class BatchCase(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.respond = lambda params: message(answer(), input_tokens=1000, output_tokens=200)
        self.sdk = FakeBatchSdk(lambda params: self.respond(params))
        self.transcriber = ClaudeTranscriber(self.sdk, MODEL)
        self.factory_calls = 0
        self.clock = dt.datetime.now
        self.desk = self.new_desk()

    def new_desk(self):
        """a fresh desk on the same files (another process)"""
        self.book = BatchBook(self.tmp / "batch.json")
        self.inbox = BatchInbox(self.tmp / "batch")
        return BatchDesk(self.book, self.inbox, self.api, now=lambda: self.clock())

    def api(self):
        self.factory_calls += 1
        return self.transcriber.batch_api()

    def ask(self, n: int, submit: bool = True, version: str = "v1", effort: str = "medium"):
        return self.desk.answer(page_slot(n, version), f"Seite {n}", page_params(n, effort), submit)

    def state(self, n: int, version: str = "v1") -> str:
        return self.desk.state(page_slot(n, version))

    @staticmethod
    def cid(n: int) -> str:
        return page_slot(n).key
