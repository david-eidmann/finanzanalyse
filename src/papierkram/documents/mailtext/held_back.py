"""A conversation held back (never rendered, staged or sent) and why: the handle (betreff | absender |
id | konto | adresse), the pattern that hit and where it stands (regeln = a rules file, aufruf = the
command line). through_subject is set when the conversation was not hit itself but caught through the
same subject as a held conversation or an address-excluded mail (a forward to another party carries
the held text): it holds that subject (without prefixes, casefolded).
Handle 'name' (ConversationNames) is no hold: the conversation goes the local path in the same run
(MailTextPlan.local_only); verdict: '' = certain locally, else the classification's familie | unklar |
fehler (a failed call), never the excerpts."""
from __future__ import annotations

from dataclasses import dataclass

from .conversation import Conversation


@dataclass(frozen=True)
class HeldBack:
    ADDRESS = "adresse"         # handle: same subject as a mail of an [mail] ohne_adresse mailbox (never archived)

    conversation: Conversation
    handle: str
    pattern: str
    origin: str
    through_subject: str = ""
    verdict: str = ""           # handle 'name': '' certain, familie | unklar | fehler after classification
