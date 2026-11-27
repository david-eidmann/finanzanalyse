"""Rotation of daily backup files (ported from the Stechuhr): per kind the newest keep_days
files stay, of every older month only its newest one."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from .backup_layout import BackupLayout

log = logging.getLogger("finanzanalyse.backup.rotation")


class BackupRotation:
    def __init__(self, keep_days: int, patterns: tuple[re.Pattern, ...] = BackupLayout.DAILY_PATTERNS):
        if keep_days < 1:
            raise ValueError(f"keep_days must be >= 1, got {keep_days}")
        self.keep_days = keep_days
        self.patterns = patterns

    def rotate(self, folder: Path) -> list[Path]:
        """delete what the rule does not keep; returns the removed paths"""
        removed = []
        for pattern in self.patterns:
            dated = BackupLayout.daily_files(folder, pattern)  # newest first
            keep = {p for _d, p in dated[:self.keep_days]}
            newest_of_month: dict[tuple[int, int], Path] = {}
            for d, p in dated[self.keep_days:]:
                newest_of_month.setdefault((d.year, d.month), p)
            keep |= set(newest_of_month.values())
            for _d, p in dated:
                if p not in keep:
                    p.unlink()
                    removed.append(p)
        if removed:
            log.info("rotation in %s removed %d file(s)", folder, len(removed))
        return removed

    @staticmethod
    def prune_newest(folder: Path, pattern: re.Pattern, keep: int) -> list[Path]:
        """keep only the newest `keep` files whose name matches (timestamped safety copies)"""
        files = sorted((p for p in Path(folder).iterdir() if pattern.match(p.name)),
                       key=lambda p: p.name, reverse=True)
        for p in files[keep:]:
            p.unlink()
        return files[keep:]
