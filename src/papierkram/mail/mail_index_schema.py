"""Schema of mail_index.db, with its own version (independent of the main DB's migrations).

The mail index is a cache: when the stored version differs from VERSION, all tables are
dropped and recreated, and the next 'papierkram mail index' reads every mbox again. Only the
'last_checked' mark of the /mails skill survives such a rebuild (kept in meta)."""
from __future__ import annotations

import logging
import sqlite3

log = logging.getLogger("papierkram.mail.schema")


class MailIndexSchema:
    VERSION = 1
    KEEP_META = ("last_checked",)

    DDL = """
    CREATE TABLE IF NOT EXISTS meta (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    -- one row per mbox file and its incremental bookkeeping
    CREATE TABLE mbox_file (
        id            INTEGER PRIMARY KEY,
        account       TEXT NOT NULL,
        folder        TEXT NOT NULL,
        path          TEXT NOT NULL UNIQUE,
        size          INTEGER NOT NULL DEFAULT 0,   -- file size at the last run
        mtime_ns      INTEGER NOT NULL DEFAULT 0,
        resume_offset INTEGER NOT NULL DEFAULT 0,   -- start of the last message read (re-read next run)
        resume_probe  TEXT NOT NULL DEFAULT '',     -- hash of the bytes there (detects a rewrite)
        head_probe    TEXT NOT NULL DEFAULT '',     -- hash of the first message's start
        indexed_at    TEXT
    );
    -- one row per distinct message (deduplicated by Message-ID across folders)
    CREATE TABLE message (
        id               INTEGER PRIMARY KEY,
        message_key      TEXT NOT NULL UNIQUE,
        date             TEXT,                -- local time ISO
        from_name        TEXT NOT NULL DEFAULT '',
        from_addr        TEXT NOT NULL DEFAULT '',
        from_domain      TEXT NOT NULL DEFAULT '',
        to_addrs         TEXT NOT NULL DEFAULT '',
        subject          TEXT NOT NULL DEFAULT '',
        size             INTEGER NOT NULL DEFAULT 0,
        attachment_count INTEGER NOT NULL DEFAULT 0,
        finance_class    TEXT,                -- NULL = not finance relevant
        finance_level    TEXT,                -- 'hoch' | 'mittel'
        finance_score    INTEGER NOT NULL DEFAULT 0,
        finance_reason   TEXT NOT NULL DEFAULT '',
        finance_signals  TEXT NOT NULL DEFAULT '',
        parse_error      TEXT,                -- set when the message could not be parsed
        indexed_at       TEXT NOT NULL
    );
    CREATE INDEX message_date ON message(date);
    CREATE INDEX message_domain ON message(from_domain);
    CREATE INDEX message_finance ON message(finance_class, date);
    CREATE INDEX message_indexed ON message(indexed_at);
    -- every place a message is stored (INBOX, Sent, Trash, ...)
    CREATE TABLE copy (
        id         INTEGER PRIMARY KEY,
        message_id INTEGER NOT NULL REFERENCES message(id) ON DELETE CASCADE,
        file_id    INTEGER NOT NULL REFERENCES mbox_file(id) ON DELETE CASCADE,
        offset     INTEGER NOT NULL,
        length     INTEGER NOT NULL,
        deleted    INTEGER NOT NULL DEFAULT 0,   -- X-Mozilla-Status expunged flag
        UNIQUE (file_id, offset)
    );
    CREATE INDEX copy_message ON copy(message_id);
    CREATE TABLE attachment (
        message_id   INTEGER NOT NULL REFERENCES message(id) ON DELETE CASCADE,
        position     INTEGER NOT NULL,
        filename     TEXT NOT NULL,
        content_type TEXT NOT NULL,
        size         INTEGER NOT NULL,
        PRIMARY KEY (message_id, position)
    );
    CREATE INDEX attachment_type ON attachment(content_type);
    -- full text: rowid = message.id
    CREATE VIRTUAL TABLE message_fts USING fts5(
        subject, sender, attachments, body,
        tokenize = 'unicode61 remove_diacritics 2'
    );
    """

    TABLES = ("message_fts", "attachment", "copy", "message", "mbox_file")

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def ensure(self) -> bool:
        """create or rebuild the schema; True if the index was (re)created empty"""
        self.conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        row = self.conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
        if row is not None and int(row[0]) == self.VERSION:
            return False
        if row is not None:
            log.info("mail index schema %s -> %s: rebuilding", row[0], self.VERSION)
        kept = {k: v for k, v in self.conn.execute("SELECT key, value FROM meta")
                if k in self.KEEP_META}
        drops = "".join(f"DROP TABLE IF EXISTS {table};" for table in self.TABLES)
        self.conn.executescript(f"BEGIN; {drops} DELETE FROM meta; {self.DDL} COMMIT;")
        kept["schema_version"] = str(self.VERSION)
        self.conn.executemany("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", kept.items())
        return True
