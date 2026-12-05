"""What a gated call asks for - the identity of a batch request (Gunnar's review 2026-12-05: the subject, not
the parameters).

subject: the thing that waits (stage + page / first page of a window / document). While a request for a subject
is open in a batch, nothing is sent for it - whatever its parameters are now (date, effort, model, catalogue).
compat: SHA-256 over what must not have changed for a fetched answer to be usable (the content of the request;
for a masked text call also the fingerprint of the placeholder table, with_guard). A fetched answer whose compat
differs is stale: paid and booked, but not used. stage / ledger_key: the stage and key of the ledger line written
when the answer is fetched (scan/kosten.jsonl). key: sha256(subject) as hex - the name of the request in the
book, the inbox, the outbox and the ledger; never sent: the custom_id in a batch is BatchEntry.wire_id(key),
unique per entry, so a batch of the same subject from another entry can never be taken for this one.

of_params(params): the fallback for a caller without an identity of its own - subject = compat =
RequestKey.of(params) (every change of the parameters is another request). digest(*parts): the hash callers
build compat from."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace

from .request_key import RequestKey


@dataclass(frozen=True)
class BatchSlot:
    subject: str
    compat: str
    stage: str = ""
    ledger_key: str = ""

    @property
    def key(self) -> str:
        return hashlib.sha256(self.subject.encode("utf-8")).hexdigest()

    def with_guard(self, fingerprint: str) -> "BatchSlot":
        """the same slot whose compat also covers the fingerprint (PseudonymSession.fingerprint)"""
        return replace(self, compat=self.digest(self.compat, fingerprint))

    @classmethod
    def of_params(cls, params: dict) -> "BatchSlot":
        key = RequestKey.of(params)
        return cls(subject=key, compat=key)

    @staticmethod
    def digest(*parts) -> str:
        """SHA-256 hex over the parts (JSON, sorted keys)"""
        text = json.dumps(list(parts), sort_keys=True, ensure_ascii=True, separators=(",", ":"), default=str)
        return hashlib.sha256(text.encode("ascii")).hexdigest()
