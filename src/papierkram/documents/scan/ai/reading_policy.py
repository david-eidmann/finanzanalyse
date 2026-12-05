"""Which paid step a page needs next ('pruefen' | 'lesen' | 'klaeren' | 'drittlesen' | None) - the policy of ReadingRun.

- A page that occurs in a blocked (gesperrt) feed is never sent - also when the same bytes lie in another feed.
- leer_sicher: never sent.
- leer_unsicher / sichtschutz / the unwritten side of a separator slip: the cheap check first (after two
  paid check failures the reader decides); leer/sichtschutz -> done (thorough: read anyway, a
  disagreement keeps the page non-empty - PageVerdict); inhalt/unklar -> the reader.
- inhalt / trenner: the reader.
- Cache: a page with a reader reading of the current PagePrompt.VERSION (any model) is not read again;
  reread=True reads again a page whose current reader reading is not from the chosen reader model (resumable:
  a second run makes no call). A check of the current CheckPrompt.VERSION is not repeated.
- Verification reading (VerifyPrompt, the clarifying model - Opus again, differently framed, higher effort) for
  doubtful pages: reader art 'unklar', lesbarkeit not 'gut' on a page with content, handschrift, a separator (its
  label must be right), a check/reader disagreement on 'is anything there', or a page the local pre-check calls
  'inhalt' that the reader calls empty. Done once per reader reading (PageVerdict.verification); a second reading
  of an older kind (other prompt version or model) does not count and is made again once.
- Tie-break ('drittlesen', TieBreakPrompt, the clarifying model at its highest effort), only when thorough: a
  page whose reading of record is the reader's and whose verification reading disputes numbers
  (PageVerdict.disputes) and that has no current tie-break (PageVerdict.tie_break: same prompt version, made for
  exactly these two transcripts). Once per pair of readings; a page without disputes never gets one.
- A stage with PageFailure.MAX_PER_STAGE paid failures for the current prompt version is not sent again."""
from __future__ import annotations

from .check_prompt import CheckPrompt
from .page_failure import PageFailure
from .page_prompt import PagePrompt
from .page_verdict import PageVerdict
from .tie_break_prompt import TieBreakPrompt
from .verify_prompt import VerifyPrompt

EMPTY = ("leer", "sichtschutz")


class ReadingPolicy:
    # the prompt version of every paid step (paid failures, given up, the batch slot's compat)
    VERSIONS = {"pruefen": CheckPrompt.VERSION, "lesen": PagePrompt.VERSION, "klaeren": VerifyPrompt.VERSION,
                "drittlesen": TieBreakPrompt.VERSION}

    def __init__(self, read_model: str, clarify_model: str | None, thorough: bool = False, reread: bool = False):
        self.read_model = read_model
        self.clarify_model = clarify_model
        self.thorough = thorough
        self.reread = reread

    @property
    def stages(self) -> tuple[str, ...]:
        """every stage this policy can ask for (the tie-break only when thorough)"""
        return tuple(s for s in self.VERSIONS if s != "drittlesen" or self.thorough)

    def next_step(self, record, blocked: bool) -> str | None:
        if blocked or record.local.kind == "leer_sicher":
            return None
        check = record.check if record.check is not None and record.check.prompt_version == CheckPrompt.VERSION else None
        reading = self.reader_reading(record)
        if (self.probably_empty(record.local) and check is None and reading is None
                and not self.given_up(record, "pruefen")):
            return "pruefen"        # a check given up: the reader decides
        if reading is None:
            if check is not None and check.empty and not self.thorough:
                return None
            return self._unless_given_up(record, "lesen", PagePrompt.VERSION)
        if self.needs_second_reading(record, reading, check):
            return self._unless_given_up(record, "klaeren", VerifyPrompt.VERSION)
        if self.needs_tie_break(record):
            return self._unless_given_up(record, "drittlesen", TieBreakPrompt.VERSION)
        return None

    @staticmethod
    def probably_empty(local) -> bool:
        """local classes the cheap check decides: leer_unsicher, sichtschutz, the unwritten side of a separator"""
        return local.kind in ("leer_unsicher", "sichtschutz") or (local.kind == "trenner" and not local.written)

    def reader_reading(self, record):
        """the current reader reading (role lesen, current prompt version; with reread: of the reader model)"""
        for r in reversed(record.readings):
            if r.role == "lesen" and r.prompt_version == PagePrompt.VERSION:
                if self.reread and r.model != self.read_model:
                    return None
                return r
        return None

    def needs_second_reading(self, record, reading, check) -> bool:
        if not self.clarify_model or PageVerdict.verification(record) is not None:
            return False
        return self.doubtful(reading, check, record.local.kind)

    def needs_tie_break(self, record) -> bool:
        if not self.thorough or not self.clarify_model or PageVerdict.tie_break(record) is not None:
            return False
        return bool(PageVerdict.disputes(record))

    @staticmethod
    def doubtful(reading, check, local_kind: str) -> bool:
        answer = reading.answer
        art = reading.art
        if art in ("unklar", "trenner"):
            return True
        if art not in EMPTY and (answer.get("lesbarkeit") != "gut" or answer.get("handschrift")):
            return True
        if check is not None and (check.art in EMPTY) != (art in EMPTY) and "unklar" not in (check.art, art):
            return True
        if local_kind == "inhalt" and art in EMPTY:
            return True         # the local pre-check saw ink, the reader calls it empty (measured: glued receipts)
        return False

    @staticmethod
    def _unless_given_up(record, stage: str, version: int) -> str | None:
        if record.failures_of(stage, version) >= PageFailure.MAX_PER_STAGE:
            return None
        return stage

    @staticmethod
    def given_up(record, stage: str) -> bool:
        return record.failures_of(stage, ReadingPolicy.VERSIONS[stage]) >= PageFailure.MAX_PER_STAGE
