"""A stand-in for anthropic.Anthropic that answers direct calls AND Message Batches - no network, no key.

FakeBatchSdk(respond, now=None): respond(params) -> message (fake_sdk_client.message(...) or a plain dict of
the same shape) answers every request, direct or in a batch.
- direct: client.beta.messages.stream(**params) (as fake_sdk_client.FakeSdkClient) - recorded in `direct`;
- batches: client.messages.batches.create(requests=[{custom_id, params}]) / retrieve(id) / results(id) /
  list(limit=) (newest first) / delete(id) / cancel(id), shaped like the SDK's MessageBatch (id,
  processing_status, request_counts, created_at, expires_at, ended_at as datetime, results_url only once ended
  and while the results are there) and results (custom_id,
  result.type, result.message as a dict, result.error.error.type/.message). create checks like the API
  (custom_id pattern, unique, no stream/speed/fallbacks/betas in params) and records `created`
  ([(id, {custom_id: params})]); `deleted` the deleted ids; with_options(**kw) returns the client itself and
  records the options in `options`.
Steering (a batch runs until told otherwise):
- finish(batch_id=None): end the batch (all open ones) - every request succeeded unless fail() marked it;
- expire(batch_id, keys=None): end it with these requests (all) expired, the rest succeeded;
- fail(batch_id, keys): these requests end as errored when the batch ends;
- omit(batch_id, keys): these requests get no result line at all;
- break_results(batch_id, after): the next results() stream breaks off (connection error) after that many lines;
- forget_results(batch_id): the results are gone (results_url None; results() raises like the SDK);
- add_foreign(n=1): n ended batches of someone else (no request of ours), the newest last;
- fail_create(exc, created=False): the next create raises exc (an unclear failure), the batch is created
  anyway when created is true;
respond is called once per batch request, when the batch ends."""
from __future__ import annotations

import datetime as dt
import itertools
import json
import re
from types import SimpleNamespace

import anthropic

from documents.transcription.fake_sdk_client import FakeStream, connection_error, status_error

CUSTOM_ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")
NOT_IN_BATCH = ("stream", "speed", "fallbacks", "betas")


def as_dict(value):
    """a fake message (SimpleNamespace tree) as the plain dict the SDK's to_dict would give"""
    if isinstance(value, SimpleNamespace):
        return {k: as_dict(v) for k, v in vars(value).items()}
    if isinstance(value, dict):
        return {k: as_dict(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [as_dict(v) for v in value]
    return value


def as_namespace(value):
    """a plain dict message as attribute objects (for a direct call)"""
    if isinstance(value, dict):
        return SimpleNamespace(**{k: as_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [as_namespace(v) for v in value]
    return value


class FakeBatch:
    """one batch of the fake account"""

    def __init__(self, batch_id: str, requests: dict[str, dict], created_at: dt.datetime):
        self.id = batch_id
        self.requests = requests
        self.created_at = created_at
        self.ended_at: dt.datetime | None = None
        self.kinds: dict[str, str] = {}             # custom_id -> errored/expired/canceled (before the end)
        self.omitted: set[str] = set()
        self.messages: dict[str, dict] = {}
        self.break_after: int | None = None
        self.forgotten = False

    @property
    def ended(self) -> bool:
        return self.ended_at is not None

    def end(self, respond, when: dt.datetime) -> None:
        if self.ended:
            return
        for key, params in self.requests.items():
            if self.kinds.get(key, "succeeded") == "succeeded":
                self.messages[key] = as_dict(respond(params))
        self.ended_at = when

    def kind(self, key: str) -> str:
        return self.kinds.get(key, "succeeded")

    def snapshot(self) -> SimpleNamespace:
        counts = dict.fromkeys(("processing", "succeeded", "errored", "canceled", "expired"), 0)
        for key in self.requests:
            counts["processing" if not self.ended else self.kind(key)] += 1
        return SimpleNamespace(id=self.id, type="message_batch",
                               processing_status="ended" if self.ended else "in_progress",
                               request_counts=SimpleNamespace(**counts), created_at=self.created_at,
                               expires_at=self.created_at + dt.timedelta(hours=24), ended_at=self.ended_at,
                               results_url=(f"https://api.invalid/v1/messages/batches/{self.id}/results"
                                            if self.ended and not self.forgotten else None))

    def results(self) -> list[SimpleNamespace]:
        lines = []
        for key in reversed(list(self.requests)):          # any order, as the API
            if key in self.omitted:
                continue
            kind = self.kind(key)
            if kind == "succeeded":
                result = SimpleNamespace(type=kind, message=self.messages[key])
            elif kind == "errored":
                error = SimpleNamespace(type="invalid_request_error", message="erfundener Anfragefehler")
                result = SimpleNamespace(type=kind, error=SimpleNamespace(type="error", error=error))
            else:
                result = SimpleNamespace(type=kind)
            lines.append(SimpleNamespace(custom_id=key, result=result))
        return lines


class FakeBatches:
    def __init__(self, sdk: "FakeBatchSdk"):
        self._sdk = sdk

    def create(self, requests):
        sdk = self._sdk
        body: dict[str, dict] = {}
        for r in requests:
            key, params = r["custom_id"], r["params"]
            if not CUSTOM_ID.match(key) or key in body:
                raise AssertionError(f"custom_id {key!r} invalid or twice in one batch")
            bad = [k for k in NOT_IN_BATCH if k in params]
            if bad:
                raise AssertionError(f"batch request {key} carries {bad}")
            body[key] = json.loads(json.dumps(params))          # what went over the wire
        if not body:
            raise AssertionError("empty batch")
        failure, sdk.create_failure = sdk.create_failure, None
        batch = None
        if failure is None or failure[1]:
            batch = FakeBatch(f"msgbatch_fake{next(sdk.ids):03d}", body, sdk.now())
            sdk.batches[batch.id] = batch
            sdk.created.append((batch.id, body))
        if failure is not None:
            raise failure[0]
        return batch.snapshot()

    def retrieve(self, batch_id: str):
        return self._sdk.batch(batch_id).snapshot()

    def results(self, batch_id: str):
        batch = self._sdk.batch(batch_id)
        if not batch.ended or batch.forgotten:      # the SDK's own check of results_url
            raise anthropic.AnthropicError(f"No `results_url` for the given batch; Has it finished processing? "
                                           f"{'ended' if batch.ended else 'in_progress'}")
        lines, after = batch.results(), batch.break_after
        batch.break_after = None
        return self._broken(lines, after) if after is not None else iter(lines)

    @staticmethod
    def _broken(lines, after: int):
        yield from lines[:after]
        raise connection_error()

    def list(self, limit: int = 20):
        return iter([b.snapshot() for b in reversed(list(self._sdk.batches.values()))])

    def delete(self, batch_id: str):
        batch = self._sdk.batch(batch_id)
        if not batch.ended:
            raise status_error(anthropic.BadRequestError, 400, f"batch {batch_id} is still running")
        del self._sdk.batches[batch_id]
        self._sdk.deleted.append(batch_id)
        return SimpleNamespace(id=batch_id, type="message_batch_deleted")

    def cancel(self, batch_id: str):
        batch = self._sdk.batch(batch_id)
        for key in batch.requests:
            batch.kinds.setdefault(key, "canceled")
        batch.end(self._sdk.respond, self._sdk.now())
        return batch.snapshot()


class FakeDirectMessages:
    def __init__(self, sdk: "FakeBatchSdk"):
        self._sdk = sdk

    def stream(self, **params):
        self._sdk.direct.append(params)
        answer = self._sdk.respond(params)
        return FakeStream(as_namespace(answer) if isinstance(answer, dict) else answer)


class FakeBatchSdk:
    def __init__(self, respond, now=None):
        """respond(params) -> message; now() -> aware datetime of the fake account (default: the real UTC time)"""
        self.respond = respond
        self.now = now or (lambda: dt.datetime.now(dt.timezone.utc))
        self.batches: dict[str, FakeBatch] = {}
        self.created: list[tuple[str, dict]] = []
        self.direct: list[dict] = []
        self.deleted: list[str] = []
        self.options: list[dict] = []
        self.create_failure: tuple[BaseException, bool] | None = None
        self.ids = itertools.count(1)
        self.messages = SimpleNamespace(batches=FakeBatches(self))
        self.beta = SimpleNamespace(messages=FakeDirectMessages(self))

    @property
    def calls(self) -> list[dict]:
        """the direct calls (as FakeSdkClient.calls)"""
        return self.direct

    def with_options(self, **options):
        self.options.append(options)
        return self

    def batch(self, batch_id: str) -> FakeBatch:
        if batch_id not in self.batches:
            raise status_error(anthropic.NotFoundError, 404, f"batch {batch_id} not found")
        return self.batches[batch_id]

    # --- steering ---------------------------------------------------------------------------------------------
    def finish(self, batch_id: str | None = None) -> None:
        for batch in ([self.batch(batch_id)] if batch_id else list(self.batches.values())):
            batch.end(self.respond, self.now())

    def expire(self, batch_id: str, keys=None) -> None:
        batch = self.batch(batch_id)
        for key in (batch.requests if keys is None else self.wire(batch_id, keys)):
            batch.kinds[key] = "expired"
        batch.end(self.respond, self.now())

    def fail(self, batch_id: str, keys) -> None:
        batch = self.batch(batch_id)
        for key in self.wire(batch_id, keys):
            batch.kinds[key] = "errored"

    def omit(self, batch_id: str, keys) -> None:
        self.batch(batch_id).omitted.update(self.wire(batch_id, keys))

    @staticmethod
    def requests(body) -> set[str]:
        """the requests of a created batch without the entry's tag (the same requests in two batches compare equal)"""
        return {i.split("_", 1)[1] if "_" in i else i for i in body}

    def wire(self, batch_id: str, keys) -> list[str]:
        """the custom_ids in the batch for request keys (BatchSlot.key; the batch carries '<tag>_<key shortened>')"""
        ids = list(self.batch(batch_id).requests)
        found = []
        for key in keys:
            [match] = [i for i in ids if i == key or ("_" in i and key.startswith(i.split("_", 1)[1]))]
            found.append(match)
        return found

    def fail_create(self, exc: BaseException, created: bool = False) -> None:
        self.create_failure = (exc, created)

    def break_results(self, batch_id: str, after: int) -> None:
        self.batch(batch_id).break_after = after

    def forget_results(self, batch_id: str) -> None:
        self.batch(batch_id).forgotten = True

    def add_foreign(self, n: int = 1) -> str:
        """n ended foreign batches; the id of the last"""
        for _ in range(n):
            batch = FakeBatch(f"msgbatch_foreign{next(self.ids):03d}", {"fremd-1": {"model": "x", "max_tokens": 1}},
                              self.now())
            batch.end(lambda params: {"content": [], "stop_reason": "end_turn"}, self.now())
            self.batches[batch.id] = batch
        return batch.id

    def last_batch_id(self) -> str:
        return self.created[-1][0]
