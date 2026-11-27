"""Incremental indexing of all mbox files of a Thunderbird profile into mail_index.db.

Per mbox file the index keeps size, mtime and the offset of the last message read (plus a
fingerprint of its first bytes and of the file's first message):
  - size and mtime unchanged             -> skipped
  - fingerprints still match             -> only the part from the last message on is read
                                            (that message again: it may have been half-written);
                                            the deleted flags of known messages are re-read
  - fingerprints differ / file shrank    -> compacted or rewritten: its copies are dropped and
                                            the file is read again from the start
  - file gone                            -> its copies are dropped
Messages are deduplicated by Message-ID: a copy in another folder only adds a 'copy' row; only
new messages are parsed in full. A message that cannot be parsed is recorded with parse_error
and counted - it never aborts the run. Files are opened read-only; the profile is never written."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from .finance_filter import FinanceFilter
from .index_stats import IndexStats
from .mail_index import MailIndex
from .mailbox_file import MailboxFile
from .mbox_probe import MboxProbe
from .mbox_splitter import MboxSplitter
from .message_parser import MessageParser
from .mozilla_status import MozillaStatus
from .parsed_message import ParsedMessage
from .raw_message import RawMessage
from .repository import MailRepository

log = logging.getLogger("finanzanalyse.mail.indexer")


class MailIndexer:
    COMMIT_MESSAGES = 500
    COMMIT_BYTES = 64 * 1024 * 1024
    RECLASSIFY_BATCH = 2000

    def __init__(self, index: MailIndex, finance: FinanceFilter, progress=None):
        self.index = index
        self.repo = MailRepository(index)
        self.finance = finance
        self.parser = MessageParser()
        self.progress = progress or (lambda text: None)   # callable(str) for a line per file

    def run(self, mailboxes: list[MailboxFile]) -> IndexStats:
        stats = IndexStats(files=len(mailboxes))
        started = time.monotonic()
        rules_changed = self.index.meta("rules_fingerprint") != self.finance.rules.fingerprint
        if rules_changed and not self.index.created:
            stats.reclassified = self.reclassify()
        known = self.repo.files()
        current = {str(m.path) for m in mailboxes}
        with self.index.transaction():
            for path, row in known.items():
                if path not in current:
                    log.info("mbox gone: %s/%s", row["account"], row["folder"])
                    self.repo.delete_file(row["id"])
                    stats.files_removed += 1
        for mbox in mailboxes:
            self._index_file(mbox, known.get(str(mbox.path)), stats)
        with self.index.transaction():
            stats.orphans_removed = self.repo.delete_orphans()
            self.index.set_meta("rules_fingerprint", self.finance.rules.fingerprint)
            self.index.set_meta("last_indexed", self._now())
        stats.seconds = time.monotonic() - started
        return stats

    # --- one file --------------------------------------------------------------------------
    def _index_file(self, mbox: MailboxFile, row, stats: IndexStats) -> None:
        try:
            st = mbox.path.stat()
        except OSError as e:
            raise OSError(f"{mbox.key}: mbox nicht lesbar ({e})") from e
        if row is not None and row["size"] == st.st_size and row["mtime_ns"] == st.st_mtime_ns:
            stats.files_unchanged += 1
            return
        probe = MboxProbe(mbox.path)
        start = 0
        with self.index.transaction():
            if row is None:
                file_id = self.repo.add_file(mbox)
                head_probe = ""
            else:
                file_id = row["id"]
                head_probe = row["head_probe"]
                if self._continues(probe, row, st.st_size):
                    start = row["resume_offset"]
                    stats.flags_changed += self._refresh_flags(mbox.path, file_id, start)
                elif row["size"]:
                    log.info("mbox rewritten (compacted?): %s - reading it again", mbox.key)
                    stats.files_rewritten += 1
                    self.repo.forget_file_contents(file_id)
                    head_probe = ""
        self.progress(f"{mbox.key}: ab Byte {start:,} von {st.st_size:,}".replace(",", "."))
        resume = (start, row["resume_probe"] if (row is not None and start) else "")
        pending_msgs = pending_bytes = 0
        self.index.conn.execute("BEGIN IMMEDIATE")
        try:
            for raw in MboxSplitter(mbox.path).messages(start):
                stats.messages_read += 1
                stats.bytes_read += raw.length
                self._index_message(raw, file_id, stats)
                if raw.offset == 0:
                    head_probe = probe.take(0, raw.length)
                resume = (raw.offset, probe.take(raw.offset, raw.length))
                pending_msgs += 1
                pending_bytes += raw.length
                if pending_msgs >= self.COMMIT_MESSAGES or pending_bytes >= self.COMMIT_BYTES:
                    self.repo.save_file_state(file_id, 0, 0, resume[0], resume[1], head_probe, self._now())
                    self.index.conn.execute("COMMIT")
                    self.index.conn.execute("BEGIN IMMEDIATE")
                    pending_msgs = pending_bytes = 0
            # size/mtime of the stat before reading: a later append is seen by the next run
            self.repo.save_file_state(file_id, st.st_size, st.st_mtime_ns, resume[0], resume[1], head_probe,
                                      self._now())
            self.index.conn.execute("COMMIT")
        except BaseException:
            self.index.conn.execute("ROLLBACK")
            raise

    @staticmethod
    def _continues(probe: MboxProbe, row, size: int) -> bool:
        if size < row["size"] or not row["resume_probe"]:
            return False
        return probe.matches(row["resume_offset"], row["resume_probe"]) and probe.matches(0, row["head_probe"])

    def _refresh_flags(self, path: Path, file_id: int, before: int) -> int:
        """re-read X-Mozilla-Status of the known copies (Thunderbird edits it in place)"""
        changed = 0
        with open(path, "rb") as f:
            for copy in self.repo.copies_of_file(file_id):
                if copy["offset"] >= before:
                    break
                f.seek(copy["offset"])
                head = f.read(MozillaStatus.PROBE_BYTES)
                end = RawMessage.HEADER_END.search(head)
                deleted = MozillaStatus.from_header_bytes(head[:end.start()] if end else head).deleted
                if deleted != bool(copy["deleted"]):
                    self.repo.set_copy_deleted(copy["id"], deleted)
                    changed += 1
        return changed

    # --- one message -----------------------------------------------------------------------
    def _index_message(self, raw: RawMessage, file_id: int, stats: IndexStats) -> None:
        deleted = MozillaStatus.from_header_bytes(raw.header_bytes).deleted
        existing = self.repo.copy_at(file_id, raw.offset)
        if existing is not None:
            if existing["length"] == raw.length:   # the resumed last message, unchanged
                if deleted != bool(existing["deleted"]):
                    self.repo.set_copy_deleted(existing["id"], deleted)
                    stats.flags_changed += 1
                return
            self.repo.delete_copy(existing["id"])   # it was still being written last time
        try:
            key = self.parser.identity(raw)
        except Exception as e:  # noqa: BLE001 - a broken header block must not abort the run
            key = f"broken:{file_id}:{raw.offset}"
            log.warning("unparsable headers at %s @ %d: %s", file_id, raw.offset, type(e).__name__)
        message_id = self.repo.message_id_for_key(key)
        if message_id is None:
            parsed = self._parse(raw, key, file_id, stats)
            verdict = self.finance.classify(parsed.from_domain, parsed.subject, parsed.attachment_names,
                                            parsed.body_text)
            message_id = self.repo.insert_message(parsed, verdict, self._now())
            stats.messages_new += 1
        else:
            stats.copies_known += 1
        self.repo.add_copy(message_id, file_id, raw.offset, raw.length, deleted)

    def _parse(self, raw: RawMessage, key: str, file_id: int, stats: IndexStats) -> ParsedMessage:
        try:
            parsed = self.parser.parse(raw)
            parsed.message_key = key
            return parsed
        except Exception as e:  # noqa: BLE001 - the one place where record-and-continue is right
            stats.parse_errors += 1
            log.warning("unparsable message in file %s @ %d: %s: %s", file_id, raw.offset, type(e).__name__, e)
            return ParsedMessage(message_key=key, date=None, size=raw.length,
                                 parse_error=f"{type(e).__name__}: {e}"[:300])

    # --- rules changed ---------------------------------------------------------------------
    def reclassify(self) -> int:
        """apply the current finance rules to every indexed message (no mbox reading)"""
        count, after = 0, 0
        with self.index.transaction():
            while True:
                rows = self.repo.classification_inputs(after, self.RECLASSIFY_BATCH)
                if not rows:
                    break
                self.repo.set_finance([(r["id"], self.finance.classify(r["from_domain"], r["subject"] or "",
                                                                        r["attachments"] or "", r["body"] or ""))
                                       for r in rows])
                count += len(rows)
                after = rows[-1]["id"]
        log.info("reclassified %d messages", count)
        return count

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="microseconds")
