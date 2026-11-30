"""One row of SenderDomainTable: a sender domain with its selected attachments, those that need an
API call, their pages and estimated cost."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class SenderDomainRow:
    domain: str
    attachments: int = 0
    api: int = 0                      # need an API call (new, not text-identical)
    pages: int = 0                    # pages of those
    usd: Decimal = Decimal(0)         # their estimated cost

    def to_dict(self) -> dict:
        return {"domain": self.domain, "anhaenge": self.attachments, "an_api": self.api, "seiten": self.pages,
                "geschaetzt_usd": str(self.usd.quantize(Decimal("0.0001")))}
