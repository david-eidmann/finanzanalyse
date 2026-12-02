"""What one intake run did: a result per source, notes (folders not read, ...), the deadlines of the
documents it stored (open ones and those already lapsed at intake, DeadlineList.for_intake), and the
tokens and estimated cost (failed calls included)."""
from __future__ import annotations

import dataclasses
from decimal import Decimal

from ..archive.deadline_entry import DeadlineEntry
from ..pseudonym.pseudonym_session import PseudonymSession
from ..versions.version_report import VersionReport
from .intake_file_result import IntakeFileResult
from .not_filed_record import NotFiledRecord


@dataclasses.dataclass
class IntakeReport:
    dry_run: bool = False
    results: list[IntakeFileResult] = dataclasses.field(default_factory=list)
    notes: list[str] = dataclasses.field(default_factory=list)
    deadlines: list[DeadlineEntry] = dataclasses.field(default_factory=list)
    aborted: str | None = None       # why the run stopped early (refused key, API errors in a row, Ctrl+C)
    budget: Decimal | None = None    # the cap of the run in USD (--budget, else RunBudget.DEFAULT_USD)
    budget_default: bool = False     # the cap is the default (no --budget given)
    budget_stop: str | None = None   # how far the run got before the budget stopped it
    archive_cost_usd: Decimal | None = None   # dry-run: estimated cost of everything archived so far
    archive_failed_usd: Decimal | None = None   # dry-run: of it, paid calls whose file is not archived
    retries: int = 0                 # API calls retried after a rate limit / server / network error
    versions: VersionReport | None = None    # real run: VersionLinker.after_intake (only listed, never linked)
    boilerplate: list[str] = dataclasses.field(default_factory=list)   # left out as Beipack (BoilerplateNames)
    not_filed: NotFiledRecord | None = None  # what the run did to the list 'nicht aufgenommen' (NotFiledRun)

    def with_status(self, status: str) -> list[IntakeFileResult]:
        return [r for r in self.results if r.status == status]

    @property
    def failed(self) -> list[IntakeFileResult]:
        return self.with_status(IntakeFileResult.FAILED)

    @property
    def left_out(self) -> list[IntakeFileResult]:
        """no paper (a type left out on purpose, a decoration html): named, on the list as 'ausgelassen',
        never a failure (a run) and never 'würde scheitern' (a preview)"""
        return [r for r in self.results if r.status == IntakeFileResult.LEFT_OUT
                or r.preview == IntakeFileResult.P_LEFT_OUT]

    @property
    def without_text(self) -> list[IntakeFileResult]:
        """files for the API (sent, or to be sent) with pages without a text layer: the bank statement
        guard could not read them (scans, photos, image pages) - only the bank folder rule held"""
        return [r for r in self.results if r.no_text_pages and r.route == "api" and r.status != IntakeFileResult.FAILED
                and r not in self.would_fail]

    @property
    def mixed_released(self) -> list[IntakeFileResult]:
        """files a mixed bank folder ([ordner] bankunterlagen_gemischt) let through to the API: text PDFs
        the statement checks passed - Gunnar reads this list before the real run"""
        return [r for r in self.results if r.mixed_bank_folder and r.route == "api" and not r.bank_refused]

    @property
    def without_transcript(self) -> list[IntakeFileResult]:
        """lokal files stored (or to be stored) without a transcript: scans, images, PDFs the local reader
        cannot open, password-protected or broken files (NoTranscript)"""
        return [r for r in self.results if r.no_transcript and r.route == "lokal"
                and r.status != IntakeFileResult.FAILED and r not in self.would_fail]

    @property
    def local_by_name(self) -> list[IntakeFileResult]:
        """files that go the local path because their file name hit Gunnar's private name list"""
        return [r for r in self.results if r.private_name]

    @property
    def bank_released(self) -> list[IntakeFileResult]:
        """files for the API whose content Gunnar released from the bank rule (BankRelease) - named one
        by one in the preview and the run"""
        return [r for r in self.results if r.bank_released and r.route == "api"]

    @property
    def would_fail(self) -> list[IntakeFileResult]:
        """dry run: the files the run would not store (preview 'würde scheitern', bank refusals included,
        'zu lang', 'schon bezahlt und gescheitert')"""
        S = IntakeFileResult
        return [r for r in self.results if r.preview in (S.P_FAIL, S.P_TOO_LONG, S.P_PAID)]

    @property
    def ok(self) -> bool:
        """no file failed (a dry run: none would fail) and the run was not stopped"""
        return not self.failed and not self.aborted and not self.would_fail

    @property
    def stored_any(self) -> bool:
        return any(r.status in (IntakeFileResult.STORED, IntakeFileResult.KNOWN) and not self.dry_run
                   for r in self.results)

    @property
    def input_tokens(self) -> int:
        return sum(r.input_tokens for r in self.results)

    @property
    def output_tokens(self) -> int:
        return sum(r.output_tokens for r in self.results)

    @property
    def cost_usd(self) -> Decimal:
        """estimated cost of the calls whose model has a known price"""
        return sum((r.cost_usd for r in self.results if r.cost_usd is not None), Decimal(0))

    @property
    def pseudonymised(self) -> tuple[int, int]:
        """(text calls that went out pseudonymised, replacements in them) - counts only, never a term"""
        made = [r.pseudonymised for r in self.results if r.pseudonymised is not None]
        return len(made), sum(made)

    @property
    def pseudonym_notices(self) -> list[str]:
        """answers naming a protected term the call did not send, per kind (PseudonymSession.notices)"""
        return PseudonymSession.notices(k for r in self.results for k in r.pseudonym_unsent)

    @property
    def unpriced_models(self) -> list[str]:
        return sorted({r.model for r in self.results if r.output_tokens and r.cost_usd is None})

    @property
    def estimated_usd(self) -> Decimal:
        """sum of the estimates of the files that need (or needed) an API call"""
        return sum((r.estimated_usd for r in self.results if r.estimated_usd is not None), Decimal(0))

    @property
    def models(self) -> list[str]:
        return sorted({r.model for r in self.results if r.model})

    def preview_counts(self) -> dict[str, int]:
        """dry run: files per IntakeFileResult preview label (all labels, 0 included)"""
        return {label: sum(1 for r in self.results if r.preview == label) for label in IntakeFileResult.PREVIEWS}

    def to_dict(self) -> dict:
        counts = {}
        for r in self.results:
            counts[r.status] = counts.get(r.status, 0) + 1
        return {"probelauf": self.dry_run, "anzahl": counts,
                "vorschau": self.preview_counts() if self.dry_run else None, "dateien": [r.to_dict() for r in self.results],
                "zu_tun": [e.to_dict() for e in self.deadlines],
                "kosten": {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                           "usd": str(self.cost_usd.quantize(Decimal("0.0001"))), "modelle": self.models,
                           "ohne_preis": self.unpriced_models},
                "pseudonymisiert": dict(zip(("aufrufe", "ersetzungen"), self.pseudonymised)),
                "pseudonym_hinweise": self.pseudonym_notices,
                "hinweise": list(self.notes), "fehlgeschlagen": len(self.failed),
                "wuerde_scheitern": len(self.would_fail) if self.dry_run else None,
                "ohne_textschicht": [r.source for r in self.without_text],
                "aus_gemischtem_bankordner": [r.source for r in self.mixed_released],
                "freigegebene_bankunterlagen": [r.source for r in self.bank_released],
                "ohne_abschrift": [r.source for r in self.without_transcript],
                "nur_lokal_wegen_name": [{"quelle": r.source, "muster": r.private_name} for r in self.local_by_name], "abgebrochen": self.aborted,
                "budget_usd": str(self.budget) if self.budget is not None else None,
                "budget_standard": self.budget_default, "budget_stopp": self.budget_stop,
                "geschaetzt_usd": str(self.estimated_usd.quantize(Decimal("0.0001"))),
                "archiv_bisher_usd": str(self.archive_cost_usd.quantize(Decimal("0.0001")))
                if self.archive_cost_usd is not None else None,
                "archiv_bisher_gescheitert_usd": str(self.archive_failed_usd.quantize(Decimal("0.0001")))
                if self.archive_failed_usd is not None else None, "wiederholungen": self.retries,
                "fassungen": self.versions.to_dict() if self.versions is not None else None,
                "beipack_ausgelassen": list(self.boilerplate),
                "nicht_aufgenommen": self.not_filed.to_dict() if self.not_filed is not None else None}
