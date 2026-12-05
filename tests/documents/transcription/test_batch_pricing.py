"""The batch price: ModelPricing/ModelCatalog with batch (half of every token kind), TranscriptionUsage.batch from
usage.service_tier, sums keep each part's mark. Invented token counts."""
import unittest
from decimal import Decimal
from types import SimpleNamespace

from documents.transcription.fake_sdk_client import message
from papierkram.documents.batch.batch_message import BatchMessage
from papierkram.documents.transcription.model_catalog import ModelCatalog
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage

MODEL = "claude-sonnet-5-5"


class BatchPriceTest(unittest.TestCase):
    def test_half_of_every_token_kind(self):
        pricing = ModelCatalog.pricing(MODEL)
        args = (10_000, 2_000, 3_000, 4_000, 1_000)
        self.assertEqual(pricing.cost(*args, batch=True), pricing.cost(*args) / 2)
        self.assertEqual(ModelCatalog.cost(MODEL, *args, batch=True), pricing.cost(*args) * Decimal("0.5"))
        self.assertIsNone(ModelCatalog.cost("unbekannt", 1, 1, batch=True))

    def test_usage_batch_from_service_tier(self):
        direct = message(input_tokens=1000, output_tokens=500)
        usage = TranscriptionUsage.of_message(direct, MODEL)
        self.assertFalse(usage.batch)
        direct.usage.service_tier = "batch"
        batch = TranscriptionUsage.of_message(direct, MODEL)
        self.assertTrue(batch.batch)
        self.assertEqual(batch.cost(), usage.cost() / 2)
        direct.usage.service_tier = "standard"
        self.assertFalse(TranscriptionUsage.of_message(direct, MODEL).batch)

    def test_batch_message_is_priced_as_batch(self):
        fetched = BatchMessage.of({"model": MODEL, "usage": {"input_tokens": 1000, "output_tokens": 500}})
        usage = TranscriptionUsage.of_message(fetched, MODEL)
        self.assertTrue(usage.batch)
        self.assertEqual(usage.cost(), ModelCatalog.cost(MODEL, 1000, 500) / 2)

    def test_iterations_inherit_the_mark(self):
        it = [SimpleNamespace(type="message", model=MODEL, input_tokens=100, output_tokens=10),
              SimpleNamespace(type="fallback_message", model="claude-opus-5-5", input_tokens=100, output_tokens=10)]
        msg = message(iterations=it)
        msg.usage.service_tier = "batch"
        usage = TranscriptionUsage.of_message(msg, MODEL)
        self.assertTrue(usage.batch)
        self.assertTrue(all(p.batch for p in usage.parts))

    def test_total_keeps_each_part(self):
        a = TranscriptionUsage(MODEL, 1000, 100, batch=True)
        b = TranscriptionUsage(MODEL, 1000, 100)
        mixed = TranscriptionUsage.total([a, b])
        self.assertFalse(mixed.batch)
        self.assertEqual(mixed.cost(), a.cost() + b.cost())
        self.assertTrue(TranscriptionUsage.total([a, a]).batch)
