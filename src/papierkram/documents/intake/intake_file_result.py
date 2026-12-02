"""What the intake did with one source - for Gunnar (IntakeReportText) and for agents (to_dict)."""
from __future__ import annotations

import dataclasses
from decimal import Decimal


@dataclasses.dataclass
class IntakeFileResult:
    STORED, KNOWN, WAITING, FAILED, CHECKED = "gespeichert", "schon im Archiv", "wartet", "fehlgeschlagen", "geprüft"
    LEFT_OUT = "ausgelassen"           # no paper (NotPaperworkError): left out on purpose, never a failure
    # why a file waits (wait_reason)
    WAIT_LIMIT, WAIT_BUDGET, WAIT_LEADER = "--limit", "Budget", "andere Datei"
    # what the dry run expects for the file (preview, JSON 'vorschau')
    PREVIEWS = (P_NEW, P_KNOWN, P_TWIN, P_VERSION, P_FAIL, P_TOO_LONG, P_PAID, P_WAIT, P_LEFT_OUT) = (
        "neu", "schon im Archiv", "doppelt im Lauf", "Fassung", "würde scheitern", "zu lang für einen Aufruf",
        "schon bezahlt und gescheitert", "wartet", "ausgelassen")
    # how its transcript is made (JSON 'abschrift'): by the API from the file, or read locally (a
    # locally read type - only the header from the API - or a lokal source)
    TRANSCRIPT_API, TRANSCRIPT_LOCAL = "api", "lokal"

    source: str                        # the source path as given / found
    origin: str                        # IntakeSource.origin
    route: str                         # 'api' | 'lokal'
    status: str = CHECKED
    sha256: str | None = None
    stored_path: str | None = None     # 'dokumente/<jahr>/<datei>'
    title: str = ""
    tags: tuple[str, ...] = ()
    akten: tuple[str, ...] = ()
    matched_akten: list[str] = dataclasses.field(default_factory=list)   # 'haus/x (über Vertragsnummer ...)'
    added: list[str] = dataclasses.field(default_factory=list)           # duplicate: presets merged
    source_removed: bool = False
    reason: str | None = None          # failed: why; dry-run: why it would fail
    wait_reason: str | None = None     # WAITING: WAIT_LIMIT, WAIT_BUDGET or WAIT_LEADER
    note: str = ""                     # 'gleicher Inhalt wie a.pdf', 'wartet auf a.pdf (gleicher Text)'
    version_of: str | None = None      # stored (or would be stored) as a version of this main document
    bank_refused: bool = False         # refused as a bank statement (never to the API)
    too_long: bool = False             # refused: the transcript would not fit into one answer (OutputLimit)
    paid_failure: bool = False         # refused: the content failed after a paid call before (PaidFailures)
    left_out: bool = False             # no paper (a type left out on purpose, a decoration html): not a failure
    removed: bool = False              # left out: Gunnar removed this content (removal record), with left_out
    header_only: bool = False          # read locally (docx, xlsx, csv ...): the API only fills the header
    no_text_pages: int = 0             # for the API: pages without text layer - not checkable for a statement
    mixed_bank_folder: str | None = None   # for the API: released by this mixed bank folder (checked, no statement)
    bank_released: bool = False        # for the API: its content is on Gunnar's release list (BankRelease)
    no_transcript: str = ""            # lokal: stored without a transcript, and why (NoTranscript)
    private_name: str = ""             # lokal because its file name hit this pattern of [privat] nur_lokal
    estimated_usd: Decimal | None = None   # estimate of its API call(s) (files that need one)
    calls: int | None = None           # API calls its transcription needs (> 1: page ranges); None: no call
    estimate_from_size: bool = False   # page count unknown (PDF not readable locally): estimate from the size
    preview: str | None = None         # dry run only: one of PREVIEWS
    kind: str | None = None            # 'pdf', 'jpg', ...
    size_bytes: int | None = None
    pages: int | None = None
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal | None = None
    pseudonymised: int | None = None   # a pseudonymised text call made its header: replacements (counts only)
    pseudonym_unsent: tuple[str, ...] = ()   # its answer named protected terms (kinds) it was never sent (notice)

    @property
    def ok(self) -> bool:
        return self.status != self.FAILED

    @property
    def file_name(self) -> str:
        return self.source.replace("\\", "/").rsplit("/", 1)[-1]

    @property
    def transcript(self) -> str:
        return self.TRANSCRIPT_LOCAL if self.header_only or self.route == "lokal" else self.TRANSCRIPT_API

    def to_dict(self) -> dict:
        return {"quelle": self.source, "herkunft": self.origin, "weg": self.route, "status": self.status,
                "id": self.sha256, "ablage": self.stored_path, "titel": self.title, "tags": list(self.tags),
                "akten": list(self.akten), "akten_erkannt": list(self.matched_akten), "ergaenzt": list(self.added),
                "quelle_entfernt": self.source_removed, "grund": self.reason, "typ": self.kind,
                "groesse": self.size_bytes, "seiten": self.pages, "modell": self.model,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "kosten_usd": str(self.cost_usd) if self.cost_usd is not None else None,
                "wartet_wegen": self.wait_reason, "hinweis": self.note or None, "fassung_von": self.version_of,
                "kontoauszug_abgelehnt": self.bank_refused, "zu_lang": self.too_long,
                "bezahlt_gescheitert": self.paid_failure, "ausgelassen": self.left_out,
                "abschrift": self.transcript, "nur_kopf_api": self.header_only and self.route == "api",
                "seiten_ohne_text": self.no_text_pages, "gemischter_bankordner": self.mixed_bank_folder,
                "freigegebene_bankunterlage": self.bank_released, "ohne_abschrift": self.no_transcript or None,
                "nur_lokal_wegen_name": self.private_name or None,
                "pseudonymisiert": self.pseudonymised,
                "pseudonym_nicht_gesendet": list(self.pseudonym_unsent) or None,
                "aufrufe": self.calls, "schaetzung_aus_groesse": self.estimate_from_size,
                "vorschau": self.preview,
                "geschaetzt_usd": str(self.estimated_usd.quantize(Decimal("0.0001")))
                if self.estimated_usd is not None else None}
