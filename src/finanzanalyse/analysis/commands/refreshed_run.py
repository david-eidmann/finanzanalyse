"""What every analysis command starts with: sync the Akten index, categorise, store the automatic Akte
links, then build the AnalysisRun once (the recurring detector takes seconds on real data)."""
from __future__ import annotations

import datetime as dt

from ...contracts.repository import ContractRepository
from ...documents.akten_index import AktenIndex
from ..analysis_service import AnalysisService
from ..rules_root import RulesRoot


class RefreshedRun:
    def __init__(self, ctx, quiet: bool = False, today: dt.date | None = None):
        AktenIndex(ctx).refresh(quiet=quiet)
        self.service = AnalysisService(ctx.database, today)
        self.categorize_result = self.service.refresh(RulesRoot.from_context(ctx))
        self.akten = tuple(ContractRepository(ctx.database).all())
        self.run = self.service.run()
