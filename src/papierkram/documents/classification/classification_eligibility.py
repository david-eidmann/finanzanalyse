"""May the classification call of 'dokumente einstufen' see this archived document? The rule in force: plain text
may go to the API when everything sensitive is pseudonymised - but never a document that is local for a reason
that forbids it. Decided from what the index knows (fail closed: what cannot be told apart gets no call):

- call: not nur_lokal and its header came from the API ([transkription] quelle = api) - its content went
  there already; the classification call sends far less of it, pseudonymised.
- call: a mail conversation (.mailtext) with nur_lokal whose header came from the API - that is exactly a
  conversation local only because of the private name list and caught up pseudonymised by 'dokumente mailtexte
  --namen-nachholen' (which checked the switch, the name hit and every hold-back); only while the switch
  [pseudonym] familiengespraeche_zur_api is on.
- no call, everything else: nur_lokal for any other or unknown reason (the lokal/ folder, --lokal, a hold-back
  handle, a file name with a private name, a conversation not caught up yet), a document stored locally without
  an API header (quelle lokal: versions, '--lokal', bank rule, scans without text), and any document with a mail
  origin from or to a shared mailbox of [mail] ohne_adresse (regeln/archivquellen.toml).
Documents without a call are estimated by the table of regeln/einstufung.toml (ClassificationRules.estimate)."""
from __future__ import annotations

from ..archive.archived_document import ArchivedDocument
from ..archive.provenance import Provenance


class ClassificationEligibility:
    MAIL_CONVERSATION = ".mailtext"
    OK = ""
    SHARED_MAILBOX = "gemeinsames Postfach"
    LOCAL = "nur lokal"
    LOCAL_CONVERSATION = "Familiengespräch, Schalter aus"
    NO_API_HEADER = "lokal abgelegt, nie bei der API"

    def __init__(self, switch_on: bool, shared_mailboxes: tuple[str, ...] = ()):
        self.switch_on = switch_on
        self.shared = frozenset(a.strip().casefold() for a in shared_mailboxes if a.strip())

    def reason(self, doc: ArchivedDocument) -> str:
        """"" = the document may get the pseudonymised classification call; else why not (German, short)"""
        if self._from_shared_mailbox(doc):
            return self.SHARED_MAILBOX
        if doc.transcription_source != "api":
            return self.NO_API_HEADER
        if not doc.local_only:
            return self.OK
        if doc.path.lower().endswith(self.MAIL_CONVERSATION):
            return self.OK if self.switch_on else self.LOCAL_CONVERSATION
        return self.LOCAL

    def _from_shared_mailbox(self, doc: ArchivedDocument) -> bool:
        if not self.shared:
            return False
        for origin in doc.origins:
            if origin.art == Provenance.MAIL and any(a in (origin.absender or "").casefold() for a in self.shared):
                return True
        return False
