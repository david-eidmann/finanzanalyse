"""The intake's bank rule on the text a header call would send - the same gate the intake's last check applies
to every header-only request (Intake.transcriber_for -> BankRule.check with the extracted text), called, not
copied: the BankRule object the intake builds (guard, bank copies, Gunnar's release list
[freigabe] bankunterlagen_sha256).

What is checked is exactly what would be sent: the transcript, staged as a text file (scan/ablage/kopf-D<n>.txt,
removed right after) with the document's original name - not the PDF, whose bytes the rule's export sniffing
reads as a bank's PDF statement format (a header-only request of the intake never carries a PDF). Gunnar's
release is asked through the rule for the sha256 of the document's assembled PDF (the deterministic bytes that
will be archived): a released document gets its header call."""
from __future__ import annotations

import hashlib

from ....core.atomic_writer import AtomicWriter
from ...intake.bank_statement_error import BankStatementError
from ...intake.intake import Intake
from ...localtext.extracted_text import ExtractedText
from ..scan_store import ScanStore
from .document_assembler import DocumentAssembler
from .planned_pages import PlannedPages


class HeaderBankCheck:
    def __init__(self, ctx, store: ScanStore):
        self.rule = Intake(ctx, quiet=True).guard
        self.store = store
        self.assembler = DocumentAssembler(store)

    def refusal(self, ref: str, pages: PlannedPages, text: str) -> str:
        """'' when the header request may go to the API, else the rule's reason (German)"""
        self.store.paths.staging.mkdir(parents=True, exist_ok=True)
        path = AtomicWriter(self.store.paths.staging / f"kopf-{ref}.txt").write_text(text)
        try:
            self.rule.check(path, text, pages.original_name(), extracted=ExtractedText(text))
        except BankStatementError as e:
            if self.rule.is_released(hashlib.sha256(self.assembler.pdf_bytes(pages.assembly())).hexdigest()):
                return ""
            return str(e).replace(path.name, ref, 1)
        finally:
            path.unlink(missing_ok=True)
        return ""
