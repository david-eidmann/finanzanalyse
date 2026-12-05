"""What is put in front of a transcriber (ClaudeTranscriber.defer_to): its _call asks answer(name, params, slot)
first. The answer is a fetched message (BatchMessage), DIRECT (send it as today) or a BatchPendingError (queued
for the next submit, or the subject waits in an open batch). slot: what the call asks for (BatchSlot); None:
BatchSlot.of_params(params) - every change of the parameters is then another request. submit=False: an
immediate run or a stage without batch - takes what was fetched, waits for what is open, sends everything else
direct. done(slot): the stage stored the answer of that call (fetched or direct) - only then does flush() remove
its inbox file and clear the subject's direct mark and failures."""
from __future__ import annotations

from .batch_slot import BatchSlot


class BatchGate:
    DIRECT = object()       # sentinel: the caller sends the request itself

    def __init__(self, desk, submit: bool):
        self.desk = desk
        self.submit = submit

    def answer(self, name: str, params: dict, slot: BatchSlot | None = None):
        return self.desk.answer(slot or BatchSlot.of_params(params), name, params, self.submit)

    def state(self, slot: BatchSlot) -> str:
        """'da' | 'wartet' | 'direkt' | 'neu' (BatchDesk.state)"""
        return self.desk.state(slot)

    def done(self, slot: BatchSlot) -> None:
        self.desk.done(slot)
