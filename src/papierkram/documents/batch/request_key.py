"""The identity of one paid request (BatchSlot.of_params: subject and compat of a caller without an identity
of its own; 64 hex characters): SHA-256 over the canonical JSON of the request's parameters without the transport
options (betas, fallbacks - the batch endpoint takes neither, the answer does not depend on them).

image_ids: a logical id per base64 image block of messages[*].content, in order (e.g.
'<page hash>:<edge>:<rotation>[:<band>]'); the block's data is replaced by 'id:<image id>', so the key is known
before the image is rendered and does not hang on JPEG bytes. A text call is keyed on its MASKED parameters:
a changed term list gives another key, so an old answer is never mapped back with a wrong placeholder table."""
from __future__ import annotations

import copy
import hashlib
import json


class RequestKey:
    TRANSPORT = ("betas", "fallbacks")

    @classmethod
    def of(cls, params: dict, image_ids=()) -> str:
        data = {k: copy.deepcopy(v) for k, v in params.items() if k not in cls.TRANSPORT}
        image_ids = tuple(image_ids)
        if image_ids:
            blocks = cls._image_blocks(data)
            if len(blocks) != len(image_ids):
                raise ValueError(f"{len(image_ids)} image ids for {len(blocks)} image blocks")
            for block, image_id in zip(blocks, image_ids):
                block["source"]["data"] = "id:" + str(image_id)
        text = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("ascii")).hexdigest()

    @staticmethod
    def _image_blocks(params: dict) -> list[dict]:
        blocks = []
        for message in params.get("messages") or ():
            content = message.get("content")
            if not isinstance(content, list):
                continue
            blocks += [b for b in content if isinstance(b, dict) and b.get("type") == "image"
                       and isinstance(b.get("source"), dict) and b["source"].get("type") == "base64"]
        return blocks
