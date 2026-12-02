"""The section of 'scan stand' (ScanStatus.SECTIONS) that rewrites the review page and names it, with the
check sum line of the page accounting. Built as ReviewSection(store); the separator side comes from the data
directory's settings.toml ([scan] trenner), as ScanStatus hands over only the store."""
from __future__ import annotations

from ....core.config import Config
from ....core.data_dir import DataDir
from ..scan_settings import ScanSettings
from ..scan_store import ScanStore
from .review_page import ReviewPage


class ReviewSection:
    def __init__(self, store: ScanStore):
        self.store = store
        self.result = None
        if not store.feeds():
            return
        settings_path = DataDir(store.paths.root.parent).settings_path
        config = Config.load(settings_path) if settings_path.is_file() else Config.from_dict({})
        page = ReviewPage(store, ScanSettings.from_config(config).separator_side)
        self.summary = page.accounting().summary()
        self.result = page.write()

    def lines(self) -> list[str]:
        if self.result is None:
            return []
        s = self.summary
        check = (f"Seitenbilanz: {s.pages} Seiten gescannt = {s.document_pages} in Dokumenten + {s.empty} leer + "
                 f"{s.privacy} Sichtschutz + {s.separators} Trenner + {s.duplicates} Dubletten + {s.unclear} unklar"
                 + ("" if s.balanced and not s.problems else "  ACHTUNG: geht nicht auf"))
        return [check, self.result.line()]

    def to_dict(self) -> dict:
        if self.result is None:
            return {}
        return dict(self.result.to_dict(), bilanz=self.summary.to_dict())
