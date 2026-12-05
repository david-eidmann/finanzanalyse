"""RequestKey (stable, transport options do not count, image ids replace the bytes), MessageBatchApi.wire_params
and chunks, BatchMessage. Invented requests only."""
import unittest
from unittest import mock

from documents.batch.batch_case import page_params, page_slot
from papierkram.documents.batch.batch_error import BatchError
from papierkram.documents.batch.batch_message import BatchMessage
from papierkram.documents.batch.batch_request import BatchRequest
from papierkram.documents.batch.batch_slot import BatchSlot
from papierkram.documents.batch.message_batch_api import MessageBatchApi
from papierkram.documents.batch.request_key import RequestKey


def image_params(data: str) -> dict:
    return {"model": "m", "max_tokens": 10, "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
        {"type": "text", "text": "lies"}]}]}


class RequestKeyTest(unittest.TestCase):
    def test_stable_hex_custom_id(self):
        key = RequestKey.of(page_params(1))
        self.assertEqual(key, RequestKey.of(page_params(1)))
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        self.assertNotEqual(key, RequestKey.of(page_params(2)))

    def test_transport_options_do_not_count(self):
        bare = {k: v for k, v in page_params(1).items() if k not in ("betas", "fallbacks")}
        self.assertEqual(RequestKey.of(bare), RequestKey.of(page_params(1)))

    def test_key_order_does_not_count(self):
        params = page_params(1)
        reordered = dict(reversed(list(params.items())))
        self.assertEqual(RequestKey.of(reordered), RequestKey.of(params))

    def test_image_ids_replace_the_bytes(self):
        a, b = image_params("QUFB"), image_params("QkJC")
        self.assertNotEqual(RequestKey.of(a), RequestKey.of(b))
        self.assertEqual(RequestKey.of(a, ["s1:1600:0"]), RequestKey.of(b, ["s1:1600:0"]))
        self.assertNotEqual(RequestKey.of(a, ["s1:1600:0"]), RequestKey.of(a, ["s1:1600:90"]))
        self.assertEqual(a["messages"][0]["content"][0]["source"]["data"], "QUFB", "the params stay untouched")

    def test_image_id_count_must_match(self):
        with self.assertRaises(ValueError):
            RequestKey.of(image_params("QUFB"), ["a", "b"])
        with self.assertRaises(ValueError):
            RequestKey.of(page_params(1), ["a"])


class WireParamsTest(unittest.TestCase):
    def test_copy_without_transport_options(self):
        params = page_params(1)
        wire = MessageBatchApi.wire_params(params)
        self.assertNotIn("betas", wire)
        self.assertNotIn("fallbacks", wire)
        self.assertIn("betas", params, "the caller's params stay")
        wire["messages"][0]["content"][0]["text"] = "x"
        self.assertNotEqual(params["messages"][0]["content"][0]["text"], "x", "a deep copy")

    def test_not_allowed_in_a_batch(self):
        for bad in ({"stream": True}, {"speed": "fast"}, {"max_tokens": 0}, {"max_tokens": None}):
            with self.subTest(bad=bad), self.assertRaises(BatchError):
                MessageBatchApi.wire_params({**page_params(1), **bad})


class ChunksTest(unittest.TestCase):
    def requests(self, n: int) -> list[BatchRequest]:
        return [BatchRequest(page_slot(i), f"Seite {i}", MessageBatchApi.wire_params(page_params(i)))
                for i in range(n)]

    def test_one_part_for_few(self):
        self.assertEqual([len(p) for p in MessageBatchApi.chunks(self.requests(5))], [5])
        self.assertEqual(MessageBatchApi.chunks([]), [])

    def test_split_by_count(self):
        with mock.patch.object(MessageBatchApi, "CHUNK_REQUESTS", 2):
            self.assertEqual([len(p) for p in MessageBatchApi.chunks(self.requests(5))], [2, 2, 1])

    def test_split_by_size_and_refuse_too_large(self):
        requests = self.requests(4)
        one = MessageBatchApi.size(requests[0])
        with mock.patch.object(MessageBatchApi, "CHUNK_BYTES", one * 2 + 5):
            self.assertEqual([len(p) for p in MessageBatchApi.chunks(requests)], [2, 2])
        with mock.patch.object(MessageBatchApi, "MAX_BYTES", one - 1), self.assertRaises(BatchError):
            MessageBatchApi.chunks(requests)


class BatchMessageTest(unittest.TestCase):
    def test_attribute_access_and_batch_tier(self):
        msg = BatchMessage.of({"model": "m", "stop_reason": "end_turn",
                               "content": [{"type": "text", "text": "hallo"}],
                               "usage": {"input_tokens": 5, "output_tokens": 2, "service_tier": "standard"}})
        self.assertEqual(msg.content[0].text, "hallo")
        self.assertEqual(msg.usage.service_tier, "batch")
        self.assertIsNone(msg.stop_details)
        self.assertIsNone(msg.usage.cache_creation)
        self.assertEqual(BatchMessage.of({}).usage.service_tier, "batch")


class BatchSlotTest(unittest.TestCase):
    def test_custom_id_from_subject_only(self):
        a, b = BatchSlot("kopf:abc", "c1", "kopf", "k"), BatchSlot("kopf:abc", "c2")
        self.assertEqual(a.key, b.key)
        self.assertRegex(a.key, r"^[0-9a-f]{64}$")
        self.assertNotEqual(a.key, BatchSlot("kopf:abd", "c1").key)

    def test_guard_changes_compat_only(self):
        slot = BatchSlot("kopf:abc", "c1", "kopf", "k")
        guarded = slot.with_guard("fp1")
        self.assertEqual((guarded.subject, guarded.stage, guarded.ledger_key), ("kopf:abc", "kopf", "k"))
        self.assertNotEqual(guarded.compat, slot.compat)
        self.assertNotEqual(guarded.compat, slot.with_guard("fp2").compat)
        self.assertEqual(guarded, slot.with_guard("fp1"))

    def test_of_params(self):
        slot = BatchSlot.of_params(page_params(1))
        self.assertEqual((slot.subject, slot.compat, slot.stage), (RequestKey.of(page_params(1)),) * 2 + ("",))
