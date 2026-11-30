"""A conversation written into the run's staging folder: its standing, the intake source of its
.mailtext file and the length of its reading text (what a header call would carry)."""
from __future__ import annotations

from dataclasses import dataclass

from ..intake.intake_source import IntakeSource
from .conversation_standing import ConversationStanding


@dataclass(frozen=True)
class StagedConversation:
    standing: ConversationStanding
    source: IntakeSource
    chars: int
