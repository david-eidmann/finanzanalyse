"""One batch in the book (BatchBook): its running number nr (never reused, shown as 'B3'), id ('' while only
intended), status (unklar: written before the create call, the API may or may not have the batch; laeuft:
created and confirmed), the run stage that submitted it, when it was submitted (local time, ISO), when it
expires (from the API), the estimate in USD, the candidate batch ids found while an unclear submit is resolved,
the last request counts, and the requests: key -> BatchRequest (slot and name, no parameters). No content
- only hashes, subjects ('lesen:lesen:<page hash>') and names. tag: random hex, drawn once per entry; the custom_id
a request carries in the batch is wire_id(key) = '<tag>_<key shortened>' (the API allows ^[a-zA-Z0-9_-]{1,64}$),
so the custom_ids of two entries never meet - not even for the same subject, nor after the book was lost.
to_dict/from_dict: the German keys of batch.json, read strictly (BatchError naming the file)."""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .batch_error import BatchError
from .batch_json import BatchJson
from .batch_request import BatchRequest
from .batch_slot import BatchSlot


@dataclass
class BatchEntry:
    UNCLEAR = "unklar"
    RUNNING = "laeuft"
    STATUSES = (UNCLEAR, RUNNING)
    TAG_LENGTH = 8
    WIRE_LENGTH = 64
    VALID_TAG = re.compile(r"^[0-9a-f]{%d}$" % TAG_LENGTH)
    KEYS = ("nr", "marke", "id", "status", "stufe", "eingereicht", "laeuft_ab", "geschaetzt_usd", "kandidaten",
            "zaehler",
            "anfragen")
    REQUEST_KEYS = ("gegenstand", "passt", "stufe", "schluessel", "name")

    nr: int
    tag: str
    id: str
    status: str
    stage: str
    submitted: str
    expires_at: str = ""
    estimate_usd: Decimal = Decimal(0)
    candidates: list[str] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    requests: dict[str, BatchRequest] = field(default_factory=dict)

    @property
    def label(self) -> str:
        """'B3' or 'B3 (msgbatch_...)'"""
        return f"B{self.nr}" + (f" ({self.id})" if self.id else "")

    @classmethod
    def new_tag(cls) -> str:
        return secrets.token_hex(cls.TAG_LENGTH // 2)

    def wire_id(self, key: str) -> str:
        """the custom_id of the request with this key in this entry's batch"""
        head = self.tag + "_"
        return head + key[:self.WIRE_LENGTH - len(head)]

    def wire_ids(self) -> dict[str, BatchRequest]:
        """custom_id in the batch -> request"""
        return {self.wire_id(key): request for key, request in self.requests.items()}

    def to_dict(self) -> dict:
        return {"nr": self.nr, "marke": self.tag, "id": self.id, "status": self.status, "stufe": self.stage,
                "eingereicht": self.submitted, "laeuft_ab": self.expires_at, "geschaetzt_usd": str(self.estimate_usd),
                "kandidaten": list(self.candidates), "zaehler": dict(self.counts),
                "anfragen": {cid: {"gegenstand": r.slot.subject, "passt": r.slot.compat, "stufe": r.slot.stage,
                                   "schluessel": r.slot.ledger_key, "name": r.name}
                             for cid, r in self.requests.items()}}

    @classmethod
    def from_dict(cls, data, where: str) -> "BatchEntry":
        if not isinstance(data, dict):
            raise BatchError(f"{where}: Batch-Eintrag ist kein JSON-Objekt")
        BatchJson.fields(data, cls.KEYS, where)
        texts = ("id", "status", "stufe", "eingereicht", "laeuft_ab", "geschaetzt_usd")
        if not all(isinstance(data[k], str) for k in texts):
            raise BatchError(f"{where}: {', '.join(texts)} müssen Text sein")
        if isinstance(data["nr"], bool) or not isinstance(data["nr"], int) or data["nr"] < 1:
            raise BatchError(f"{where}: nr muss eine positive Zahl sein")
        if not isinstance(data["marke"], str) or not cls.VALID_TAG.match(data["marke"]):
            raise BatchError(f"{where}: marke {data['marke']!r} ist keine Marke aus {cls.TAG_LENGTH} Hex-Zeichen")
        if data["status"] not in cls.STATUSES:
            raise BatchError(f"{where}: Status {data['status']!r} unbekannt (möglich: {', '.join(cls.STATUSES)})")
        if data["status"] == cls.RUNNING and not data["id"]:
            raise BatchError(f"{where}: laufender Batch ohne id")
        try:
            estimate = Decimal(data["geschaetzt_usd"] or "0")
        except InvalidOperation:
            raise BatchError(f"{where}: geschaetzt_usd {data['geschaetzt_usd']!r} ist kein Betrag") from None
        candidates, counts = data["kandidaten"], data["zaehler"]
        if not isinstance(candidates, list) or not all(isinstance(c, str) for c in candidates):
            raise BatchError(f"{where}: kandidaten muss eine Liste von ids sein")
        if not isinstance(counts, dict) or not all(isinstance(v, int) for v in counts.values()):
            raise BatchError(f"{where}: zaehler muss Zahlen je Art enthalten")
        return cls(nr=data["nr"], tag=data["marke"], id=data["id"], status=data["status"], stage=data["stufe"],
                   submitted=data["eingereicht"], expires_at=data["laeuft_ab"], estimate_usd=estimate,
                   candidates=list(candidates), counts=dict(counts), requests=cls._requests(data["anfragen"], where))

    @classmethod
    def _requests(cls, data, where: str) -> dict[str, BatchRequest]:
        if not isinstance(data, dict) or not data:
            raise BatchError(f"{where}: anfragen muss Anfragen enthalten")
        requests = {}
        for cid, item in data.items():
            if not isinstance(item, dict):
                raise BatchError(f"{where}: Anfrage {cid[:12]} ist kein JSON-Objekt")
            BatchJson.fields(item, cls.REQUEST_KEYS, f"{where} Anfrage {cid[:12]}")
            if not all(isinstance(item[k], str) for k in cls.REQUEST_KEYS):
                raise BatchError(f"{where}: Anfrage {cid[:12]}: {', '.join(cls.REQUEST_KEYS)} müssen Text sein")
            request = BatchRequest(BatchSlot(item["gegenstand"], item["passt"], item["stufe"], item["schluessel"]),
                                   item["name"])
            if request.key != cid:
                raise BatchError(f"{where}: Anfrage {cid[:12]} passt nicht zu ihrem Gegenstand")
            requests[cid] = request
        return requests
