"""Which database backups exist for a data dir - asked by 'papierkram init' when finanz.db is missing:
after a lost database an empty new one must not quietly take its place while backups are there.

Looks at <data dir>/backups (daily snapshots and safety copies) and, when [backup] cloud_dir is
set, at the encrypted daily snapshots there. A cloud folder whose drive is missing cannot be
looked at; that is reported as well (it may hold the only copy)."""
from __future__ import annotations

from ..core.errors import BackupError
from .backup_layout import BackupLayout
from .backup_service import BackupService


class BackupInventory:
    def __init__(self, service: BackupService):
        self.service = service
        self.layout = service.layout

    def findings(self) -> list[str]:
        """German lines, one per place that holds (or may hold) database backups; [] = none"""
        found = []
        local = sorted(p.name for p in self.layout.local_dir.glob("finanz-*.db") if p.is_file())
        if local:
            newest = self.layout.newest_local_db()
            found.append(f"lokal {len(local)} Sicherung(en) in {self.layout.local_dir}"
                         + (f", neuester Tagesstand {newest.name}" if newest else ""))
        if self.layout.cloud_dir is not None:
            try:
                root = self.service.cloud_root(must_exist=False)
            except BackupError as e:
                found.append(f"Cloud nicht prüfbar: {e}")
                return found
            cloud = [p for _d, p in BackupLayout.daily_files(self.layout.cloud_db_dir, BackupLayout.DB_DAILY)
                     if p.name.endswith(BackupLayout.AGE)] if root.is_dir() else []
            if cloud:
                found.append(f"Cloud {len(cloud)} verschlüsselte Sicherung(en) in {root}, "
                             f"neuester Tagesstand {cloud[0].name}")
        return found
