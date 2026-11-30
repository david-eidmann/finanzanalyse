"""What the archive has cost so far: the measured cost of every document whose sidecar records it
([transkription] kosten_usd -> index column transcription_cost_usd: all calls of a document, each at
its model and cache price - ArchiveRepository.api_measured_usd), plus for the older sidecars without
it an estimate from the tokens the index holds (ArchiveRepository.api_tokens_by_model): per model
ModelCatalog.cost(input, output) - cache tokens are not in the index, so cached input counts at the
full input price: an upper bound (about 20-25 % above the bill) -, plus the paid calls whose file did
not get into the archive (PaidFailures: refused, cut off, unreadable answer, store failure ...; their
tokens are in no sidecar), named in failed_usd. A model without a known price counts nothing; it is
named in unpriced."""
from __future__ import annotations

from decimal import Decimal

from ..archive.archive_repository import ArchiveRepository
from ..notfiled.paid_failures import PaidFailures
from ..transcription.model_catalog import ModelCatalog


class ArchiveCost:
    def __init__(self, database):
        self.repo = ArchiveRepository(database)
        self.paid_failures = PaidFailures(database)
        self.unpriced: list[str] = []
        self.failed_usd = Decimal(0)        # part of total(): paid calls whose file is not archived

    def total(self) -> Decimal:
        total = self.repo.api_measured_usd()
        self.unpriced = []
        for model, input_tokens, output_tokens in self.repo.api_tokens_by_model():
            cost = ModelCatalog.cost(model, input_tokens, output_tokens)
            if cost is None:
                self.unpriced.append(model)
            else:
                total += cost
        self.failed_usd = self.paid_failures.total_usd()
        return total + self.failed_usd
