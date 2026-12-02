"""The pages of one planned document as the filing stages need them: in reading order (PageAccounting:
only its valid document pages, final rotation manual > reading > local), their page records and places, the
transcript (each page's current transcript under '<!-- Seite N -->', N counting the pages of this document),
what the readings of its pages cost, the PDF pages to assemble and the scan provenance per feed."""
from __future__ import annotations

import hashlib

from ...transcription.page_markers import PageMarkers
from ...transcription.transcription_usage import TranscriptionUsage
from ..ai.page_verdict import PageVerdict
from ..ai.usage_record import UsageRecord
from ..page_place import PagePlace
from ..page_record import PageRecord
from ..scan_store import ScanStore
from .assembly_page import AssemblyPage


class PlannedPages:
    def __init__(self, store: ScanStore, statuses, places_by_ref: dict[str, PagePlace]):
        """statuses: PageStatus of the document's pages in reading order"""
        self.store = store
        self.statuses = list(statuses)
        self.places = [places_by_ref[s.ref] for s in self.statuses]
        self.records: list[PageRecord] = [p.record for p in self.places]

    @property
    def hashes(self) -> tuple[str, ...]:
        return tuple(s.hash for s in self.statuses)

    def __len__(self) -> int:
        return len(self.statuses)

    @property
    def blocked(self) -> bool:
        """a page occurs in a blocked feed (never sent)"""
        for record in self.records:
            for sha, _ in record.occurrences:
                feed = self.store.feed_by_sha(sha)
                if feed is None or feed.blocked:
                    return True
        return False

    @property
    def unread(self) -> list[str]:
        """refs of pages without a reading (no transcript yet)"""
        return [p.ref for p, r in zip(self.places, self.records) if PageVerdict.reading(r) is None]

    def transcript(self) -> str:
        parts = []
        for n, record in enumerate(self.records, 1):
            reading = PageVerdict.reading(record)
            text = (reading.text if reading is not None else "").strip()
            parts.append(PageMarkers.marker(n) + ("\n\n" + text if text else ""))
        return "\n\n".join(parts) + "\n"

    def transcript_sha256(self) -> str:
        return hashlib.sha256(self.transcript().encode("utf-8")).hexdigest()

    def original_name(self) -> str:
        """'Scan2026-12-01_101500 S3-5+7.pdf' - the first feed and its pages (more feeds: '+ N Stapel')"""
        parts = self.feed_pages()
        feed, numbers = parts[0]
        stem = feed.file.rsplit(".", 1)[0]
        more = f" + {len(parts) - 1} Stapel" if len(parts) > 1 else ""
        return f"{stem} S{self.page_text(numbers).replace(',', '+')}{more}.pdf"

    def usages(self) -> list[TranscriptionUsage]:
        """every paid call on its pages: the cheap check, all readings, paid failures"""
        usages = []
        for record in self.records:
            items = ([record.check] if record.check is not None else []) + list(record.readings) \
                + list(getattr(record, "failures", ()))
            usages += [UsageRecord.to_usage(i.usage) for i in items if i.usage]
        return usages

    def reader_model(self) -> str:
        models = [PageVerdict.reading(r).model for r in self.records if PageVerdict.reading(r) is not None]
        return max(set(models), key=models.count) if models else ""

    def assembly(self) -> list[AssemblyPage]:
        return [AssemblyPage(p.feed, p.number, s.rotation, s.hash) for p, s in zip(self.places, self.statuses)]

    def feed_pages(self) -> list[tuple[object, list[int]]]:
        """(feed, its page numbers in reading order) per feed, in the order the feeds first appear"""
        result: dict[str, tuple[object, list[int]]] = {}
        for place in self.places:
            result.setdefault(place.feed.sha256, (place.feed, []))[1].append(place.number)
        return list(result.values())

    @staticmethod
    def page_text(numbers: list[int]) -> str:
        """'3-5,7' (runs ascending in reading order)"""
        runs: list[list[int]] = []
        for n in numbers:
            if runs and n == runs[-1][-1] + 1:
                runs[-1].append(n)
            else:
                runs.append([n])
        return ",".join(f"{r[0]}-{r[-1]}" if len(r) > 1 else str(r[0]) for r in runs)
