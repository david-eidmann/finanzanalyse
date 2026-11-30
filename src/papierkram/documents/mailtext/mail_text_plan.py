"""The result of planning one 'dokumente mailtexte' run: the free conversations (newest first, by the
last mail), the held-back ones and the selection counts; local_only: the free conversations that hit
Gunnar's private name list (handle 'name', also through a forward) - archived locally in this run."""
from __future__ import annotations

from dataclasses import dataclass

from .conversation import Conversation
from .held_back import HeldBack
from .selection_counts import SelectionCounts


@dataclass(frozen=True)
class MailTextPlan:
    conversations: tuple[Conversation, ...]
    held_back: tuple[HeldBack, ...]
    counts: SelectionCounts
    unmatched_ids: tuple[tuple[str, str], ...] = ()     # (id or Message-ID, origin) of id holds that hit no mail
    local_only: tuple[HeldBack, ...] = ()               # free conversations that go the local path (handle 'name')
