"""The files of the scan pipeline below <data dir>/scan/ (ScanPaths) - the truth for raw feeds and pages.

ingest(path): one scanner feed into the cache, idempotent by its sha256:
1. a feed with the same bytes is known: its record is returned (a new reason to block it is added - a feed
   only ever gets more private, never less);
2. the feed is copied byte-identically to scan/roh/<name>.pdf (another file of that name: <stem>_<sha8>.pdf)
   through AtomicWriter and the copy is re-hashed - a mismatch removes the copy and raises ScanError;
3. per page (PageHasher on the copy) the local findings (analyser.analyse on the copy) and a page record are
   written; a page hash seen before keeps its record (and its paid readings) and gets a further occurrence;
4. the feed record is written last: a feed record is the proof the feed is completely in the cache.
An interrupted ingest leaves at most a raw copy and page records without a feed record - the next ingest
of the same bytes reuses them.

Scan order: feeds by 'gescannt', then by 'nr' (the running number in ingest order, stable, never reused)."""
from __future__ import annotations

import datetime as dt
import logging
from pathlib import Path

from ...core.atomic_writer import AtomicWriter
from ...core.file_hash import FileHash
from .feed_record import FeedRecord
from .page_place import PagePlace
from .page_record import PageRecord
from .scan_error import ScanError
from .scan_json import ScanJson
from .scan_ledger import ScanLedger
from .scan_paths import ScanPaths

log = logging.getLogger("papierkram.documents.scan")


class ScanStore:
    def __init__(self, data_dir):
        """data_dir: ctx.data_dir (DataDir) or a plain path"""
        self.paths = ScanPaths(data_dir)
        self.ledger = ScanLedger(self.paths)
        self._feeds: dict[str, FeedRecord] | None = None       # sha256 -> record
        self._pages: dict[str, PageRecord] = {}

    # --- feeds ---------------------------------------------------------------------------------------
    def _load_feeds(self) -> dict[str, FeedRecord]:
        if self._feeds is None:
            feeds: dict[str, FeedRecord] = {}
            if self.paths.raw.is_dir():
                for file in sorted(self.paths.raw.glob("*.json")):
                    if file.name.startswith(AtomicWriter.PREFIX):
                        continue
                    record = FeedRecord.from_dict(ScanJson.read(file), file)
                    if record.sha256 in feeds:
                        raise ScanError(f"{file}: derselbe Stapel ({record.sha256[:8]}) steht zweimal im Cache")
                    feeds[record.sha256] = record
            self._feeds = feeds
        return self._feeds

    def feeds(self) -> list[FeedRecord]:
        """every ingested feed in scan order (gescannt, then nr)"""
        return sorted(self._load_feeds().values(), key=lambda f: (f.scanned, f.nr))

    def feed_by_sha(self, sha256: str) -> FeedRecord | None:
        return self._load_feeds().get(sha256)

    def feed_by_nr(self, nr: int) -> FeedRecord | None:
        return next((f for f in self._load_feeds().values() if f.nr == nr), None)

    def raw_path(self, feed: FeedRecord) -> Path:
        return self.paths.raw / feed.file

    def save_feed(self, feed: FeedRecord) -> None:
        ScanJson.write(self.paths.feed_file(feed.file), feed.to_dict())
        self._load_feeds()[feed.sha256] = feed

    # --- pages ---------------------------------------------------------------------------------------
    def page(self, page_hash: str) -> PageRecord | None:
        record = self._pages.get(page_hash)
        if record is None:
            file = self.paths.page_file(page_hash)
            if not file.exists():
                return None
            record = PageRecord.from_dict(ScanJson.read(file), file)
            if record.hash != page_hash:
                raise ScanError(f"{file}: enthält die Seite {record.hash[:12]}, nicht {page_hash[:12]}")
            self._pages[page_hash] = record
        return record

    def save_page(self, record: PageRecord) -> None:
        ScanJson.write(self.paths.page_file(record.hash), record.to_dict())
        self._pages[record.hash] = record

    def places(self) -> list[PagePlace]:
        """the global page sequence: every page of every feed in scan order"""
        places = []
        for feed in self.feeds():
            for number, page_hash in enumerate(feed.pages, 1):
                record = self.page(page_hash)
                if record is None:
                    raise ScanError(f"Stapel {feed.nr} ({feed.name}): Seite {number} fehlt im Seiten-Cache "
                                    f"({self.paths.page_file(page_hash)})")
                places.append(PagePlace(feed, number, record, len(places)))
        return places

    def place(self, ref: str) -> PagePlace:
        """'12.3' -> page 3 of feed 12"""
        try:
            nr_text, page_text = ref.strip().split(".")
            nr, number = int(nr_text), int(page_text)
        except ValueError:
            raise ScanError(f"Seite '{ref}': erwartet <Stapel>.<Seite>, z. B. 12.3") from None
        feed = self.feed_by_nr(nr)
        if feed is None:
            raise ScanError(f"Seite '{ref}': einen Stapel {nr} gibt es nicht")
        if not 1 <= number <= feed.page_count:
            raise ScanError(f"Seite '{ref}': Stapel {nr} ({feed.name}) hat {feed.page_count} Seiten")
        return next(p for p in self.places() if p.feed.sha256 == feed.sha256 and p.number == number)

    # --- ingest --------------------------------------------------------------------------------------
    def ingest(self, path: Path, *, blocked: str = "", analyser=None, hasher=None, sha256: str | None = None,
               findings: list | None = None) -> FeedRecord:
        """the feed at path into the cache (see the module docstring); analyser: LocalAnalysis-like
        (.analyse(pdf) -> list[LocalFindings]); findings: the local findings already made for these bytes
        (LocalAnalysis.analyse_many over many feeds at once) instead of the analyser; hasher: PageHasher-like
        (.hashes(pdf) -> list[str]); sha256: the source's hash when the caller already has it"""
        path = Path(path)
        sha = sha256 or FileHash.sha256(path)
        known = self.feed_by_sha(sha)
        if known is not None:
            if blocked and not known.blocked:
                known = known.with_blocked(blocked)
                self.save_feed(known)
                log.info("feed %s now blocked: %s", known.file, blocked)
            return known
        target = self._target(path.name, sha)
        if not (target.exists() and FileHash.sha256(target) == sha):
            AtomicWriter(target).copy_from(path)
            if FileHash.sha256(target) != sha:
                target.unlink(missing_ok=True)
                raise ScanError(f"{path.name}: die Kopie in {self.paths.raw} weicht vom Original ab - entfernt, "
                                "die Quelle bleibt liegen")
        if hasher is None:
            from .local.page_hasher import PageHasher
            hasher = PageHasher()
        hashes = hasher.hashes(target)
        if findings is None:
            if analyser is None:
                raise ScanError(f"{path.name}: weder lokale Befunde noch eine Analyse angegeben")
            findings = analyser.analyse(target)
        if len(findings) != len(hashes):
            raise ScanError(f"{path.name}: {len(hashes)} Seiten, aber {len(findings)} lokale Befunde")
        for number, (page_hash, local) in enumerate(zip(hashes, findings), 1):
            record = self.page(page_hash)
            if record is None:
                record = PageRecord(page_hash, ((sha, number),), local)
            else:
                record = record.with_occurrence(sha, number)
            self.save_page(record)
        stat = path.stat()
        feed = FeedRecord(nr=self._next_nr(), sha256=sha, name=path.name, file=target.name,
                          scanned=FeedRecord.scanned_of(path.name, stat.st_mtime),
                          modified=FeedRecord.iso(stat.st_mtime), taken=dt.date.today().isoformat(),
                          blocked=blocked, pages=tuple(hashes))
        self.save_feed(feed)
        log.info("ingested %s as %s (%d pages, nr %d)", path, target.name, len(hashes), feed.nr)
        return feed

    def _next_nr(self) -> int:
        return max((f.nr for f in self._load_feeds().values()), default=0) + 1

    def _target(self, name: str, sha: str) -> Path:
        """roh/<name>; taken by other bytes (or by another feed record): roh/<stem>_<sha8><suffix>"""
        name = Path(name).name
        target = self.paths.raw / name
        taken_by_record = any(f.file.casefold() == name.casefold() for f in self._load_feeds().values())
        if taken_by_record or (target.exists() and FileHash.sha256(target) != sha):
            target = self.paths.raw / f"{Path(name).stem}_{sha[:8]}{Path(name).suffix}"
        return target
