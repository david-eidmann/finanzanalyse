"""Read and write access to the tables of mail_index.db (the only place with their SQL, apart
from the query builder MailSearch)."""
from __future__ import annotations

import sqlite3

from .finance_verdict import FinanceVerdict
from .mail_index import MailIndex
from .mailbox_file import MailboxFile
from .parsed_message import ParsedMessage


class MailRepository:
    def __init__(self, index: MailIndex):
        self.index = index
        self.conn = index.conn

    # --- mbox files ----------------------------------------------------------------------
    def files(self) -> dict[str, sqlite3.Row]:
        return {r["path"]: r for r in self.conn.execute("SELECT * FROM mbox_file")}

    def add_file(self, mbox: MailboxFile) -> int:
        cur = self.conn.execute("INSERT INTO mbox_file (account, folder, path) VALUES (?, ?, ?)",
                                (mbox.account, mbox.folder, str(mbox.path)))
        return cur.lastrowid

    def save_file_state(self, file_id: int, size: int, mtime_ns: int, resume_offset: int,
                        resume_probe: str, head_probe: str, now: str) -> None:
        self.conn.execute("UPDATE mbox_file SET size = ?, mtime_ns = ?, resume_offset = ?, resume_probe = ?, "
                          "head_probe = ?, indexed_at = ? WHERE id = ?",
                          (size, mtime_ns, resume_offset, resume_probe, head_probe, now, file_id))

    def forget_file_contents(self, file_id: int) -> None:
        self.conn.execute("DELETE FROM copy WHERE file_id = ?", (file_id,))
        self.conn.execute("UPDATE mbox_file SET size = 0, mtime_ns = 0, resume_offset = 0, resume_probe = '', "
                          "head_probe = '' WHERE id = ?", (file_id,))

    def delete_file(self, file_id: int) -> None:
        self.conn.execute("DELETE FROM copy WHERE file_id = ?", (file_id,))
        self.conn.execute("DELETE FROM mbox_file WHERE id = ?", (file_id,))

    # --- copies --------------------------------------------------------------------------
    def copy_at(self, file_id: int, offset: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM copy WHERE file_id = ? AND offset = ?",
                                 (file_id, offset)).fetchone()

    def copies_of_file(self, file_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT id, offset, deleted FROM copy WHERE file_id = ? ORDER BY offset",
                                 (file_id,)).fetchall()

    def delete_copy(self, copy_id: int) -> None:
        self.conn.execute("DELETE FROM copy WHERE id = ?", (copy_id,))

    def add_copy(self, message_id: int, file_id: int, offset: int, length: int, deleted: bool) -> None:
        self.conn.execute("INSERT OR REPLACE INTO copy (message_id, file_id, offset, length, deleted) "
                          "VALUES (?, ?, ?, ?, ?)", (message_id, file_id, offset, length, int(deleted)))

    def set_copy_deleted(self, copy_id: int, deleted: bool) -> None:
        self.conn.execute("UPDATE copy SET deleted = ? WHERE id = ?", (int(deleted), copy_id))

    def copies_of_message(self, message_id: int) -> list[sqlite3.Row]:
        """live copies first"""
        return self.conn.execute(
            "SELECT c.*, f.path, f.account, f.folder FROM copy c JOIN mbox_file f ON f.id = c.file_id "
            "WHERE c.message_id = ? ORDER BY c.deleted, f.account, f.folder", (message_id,)).fetchall()

    # --- messages ------------------------------------------------------------------------
    def message_id_for_key(self, key: str) -> int | None:
        row = self.conn.execute("SELECT id FROM message WHERE message_key = ?", (key,)).fetchone()
        return row[0] if row else None

    def message(self, message_id: int) -> sqlite3.Row | None:
        return self.conn.execute("SELECT * FROM message WHERE id = ?", (message_id,)).fetchone()

    def addresses_by_key(self, keys) -> dict[str, set[str]]:
        """message_key -> every address of that mail: sender, To and Cc (lower case, as indexed); keys
        the index does not know are missing from the result"""
        result: dict[str, set[str]] = {}
        keys = sorted(set(keys))
        for start in range(0, len(keys), 500):
            chunk = keys[start:start + 500]
            rows = self.conn.execute(
                f"SELECT message_key, from_addr, to_addrs FROM message WHERE message_key IN "
                f"({', '.join('?' * len(chunk))})", chunk)
            for row in rows:
                result[row["message_key"]] = self.addresses_of(row["from_addr"], row["to_addrs"])
        return result

    def places_by_key(self, keys) -> dict[str, tuple[tuple[str, str], ...]]:
        """message_key -> (account, folder) of every live copy of that mail, sorted (the places of
        MailCatalogEntry); a key without a live copy or unknown to the index is missing from the result"""
        result: dict[str, set[tuple[str, str]]] = {}
        keys = sorted(set(keys))
        for start in range(0, len(keys), 500):
            chunk = keys[start:start + 500]
            rows = self.conn.execute(
                "SELECT m.message_key, f.account, f.folder FROM message m JOIN copy c ON c.message_id = m.id "
                "JOIN mbox_file f ON f.id = c.file_id WHERE c.deleted = 0 AND m.message_key IN "
                f"({', '.join('?' * len(chunk))})", chunk)
            for row in rows:
                result.setdefault(row["message_key"], set()).add((row["account"], row["folder"]))
        return {key: tuple(sorted(places)) for key, places in result.items()}

    @staticmethod
    def addresses_of(from_addr: str | None, to_addrs: str | None) -> set[str]:
        """every address of one mail as the index holds it - sender, To and Cc, lower case: the one
        definition of 'the addresses of a mail' (addresses_by_key, MailCatalogEntry.addresses)"""
        found = {a.strip().lower() for a in (to_addrs or "").split(",") if a.strip()}
        if from_addr and from_addr.strip():
            found.add(from_addr.strip().lower())
        return found

    def live_messages_in(self, account: str, folder: str, since: str | None = None) -> list[sqlite3.Row]:
        """messages with a live copy in exactly this account and folder (folder case ignored: IMAP 'INBOX'),
        dated since the given local ISO time if one is given, with the number of live copies there: newest
        first (by date, then by id = later indexed). For the drafts book (mail entwurf)."""
        params: list = [account, folder]
        dated = ""
        if since is not None:
            dated = "AND m.date >= ? "
            params.append(since)
        return self.conn.execute(
            "SELECT m.id, m.message_key, m.date, m.subject, m.to_addrs, m.attachment_count, f.folder, "
            "COUNT(c.id) AS copies FROM message m JOIN copy c ON c.message_id = m.id "
            "JOIN mbox_file f ON f.id = c.file_id WHERE c.deleted = 0 AND f.account = ? "
            f"AND lower(f.folder) = lower(?) {dated}GROUP BY m.id ORDER BY m.date DESC, m.id DESC",
            params).fetchall()

    def attachments(self, message_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT * FROM attachment WHERE message_id = ? ORDER BY position",
                                 (message_id,)).fetchall()

    def insert_message(self, msg: ParsedMessage, verdict: FinanceVerdict, now: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO message (message_key, date, from_name, from_addr, from_domain, to_addrs, subject, size, "
            "attachment_count, finance_class, finance_level, finance_score, finance_reason, finance_signals, "
            "parse_error, indexed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (msg.message_key, msg.date, msg.from_name, msg.from_addr, msg.from_domain, msg.to, msg.subject,
             msg.size, len(msg.attachments), verdict.category, verdict.level, verdict.score, verdict.reason,
             verdict.signals, msg.parse_error, now))
        message_id = cur.lastrowid
        self.conn.executemany(
            "INSERT INTO attachment (message_id, position, filename, content_type, size) VALUES (?, ?, ?, ?, ?)",
            [(message_id, a.position, a.filename, a.content_type, a.size) for a in msg.attachments])
        self.conn.execute("INSERT INTO message_fts (rowid, subject, sender, attachments, body) VALUES (?, ?, ?, ?, ?)",
                          (message_id, msg.subject, f"{msg.from_name} {msg.from_addr}", msg.attachment_names,
                           msg.body_text))
        return message_id

    def delete_orphans(self) -> int:
        """messages without any copy (their file was rewritten or removed)"""
        ids = [r[0] for r in self.conn.execute(
            "SELECT id FROM message m WHERE NOT EXISTS (SELECT 1 FROM copy c WHERE c.message_id = m.id)")]
        for chunk in range(0, len(ids), 500):
            part = ids[chunk:chunk + 500]
            marks = ",".join("?" * len(part))
            self.conn.execute(f"DELETE FROM message_fts WHERE rowid IN ({marks})", part)
            self.conn.execute(f"DELETE FROM message WHERE id IN ({marks})", part)
        return len(ids)

    # --- catalog (MailCatalog) ------------------------------------------------------------------
    PLACE_SEP, PLACES_SEP = "\x1f", "\x1e"      # inside one place / between places (never in a folder name)

    def catalog_rows(self, message_id: int | None = None) -> list[sqlite3.Row]:
        """every message (or one) with its live places (account SEP folder, joined): ONE query, by id"""
        where, params = ("WHERE m.id = ?", (message_id,)) if message_id is not None else ("", ())
        return self.conn.execute(
            "SELECT m.id, m.message_key, m.date, m.from_name, m.from_addr, m.from_domain, m.to_addrs, m.subject, "
            "m.attachment_count, m.finance_class, m.parse_error, "
            "(SELECT group_concat(f.account || char(31) || f.folder, char(30)) FROM copy c "
            " JOIN mbox_file f ON f.id = c.file_id WHERE c.message_id = m.id AND c.deleted = 0) AS places "
            f"FROM message m {where} ORDER BY m.id", params).fetchall()

    # --- finance classification ------------------------------------------------------------
    def classification_inputs(self, after_id: int, limit: int) -> list[sqlite3.Row]:
        """id, from_domain and the indexed texts of the next messages by id"""
        return self.conn.execute(
            "SELECT m.id, m.from_domain, f.subject, f.attachments, f.body "
            "FROM message m JOIN message_fts f ON f.rowid = m.id WHERE m.id > ? ORDER BY m.id LIMIT ?",
            (after_id, limit)).fetchall()

    def set_finance(self, rows: list[tuple[int, FinanceVerdict]]) -> None:
        self.conn.executemany(
            "UPDATE message SET finance_class = ?, finance_level = ?, finance_score = ?, finance_reason = ?, "
            "finance_signals = ? WHERE id = ?",
            [(v.category, v.level, v.score, v.reason, v.signals, mid) for mid, v in rows])

    # --- overview ------------------------------------------------------------------------
    def account_counts(self) -> list[sqlite3.Row]:
        """per account: distinct live messages, finance relevant ones, mbox bytes"""
        return self.conn.execute(
            "SELECT f.account, COUNT(DISTINCT c.message_id) AS messages, "
            "COUNT(DISTINCT CASE WHEN m.finance_class IS NOT NULL THEN c.message_id END) AS finance, "
            "(SELECT SUM(size) FROM mbox_file g WHERE g.account = f.account) AS bytes "
            "FROM mbox_file f LEFT JOIN copy c ON c.file_id = f.id AND c.deleted = 0 "
            "LEFT JOIN message m ON m.id = c.message_id GROUP BY f.account ORDER BY f.account").fetchall()

    def totals(self) -> sqlite3.Row:
        return self.conn.execute(
            "SELECT (SELECT COUNT(*) FROM message) AS messages, (SELECT COUNT(*) FROM copy) AS copies, "
            "(SELECT COUNT(*) FROM copy WHERE deleted = 1) AS deleted_copies, "
            "(SELECT COUNT(*) FROM message WHERE parse_error IS NOT NULL) AS errors, "
            "(SELECT COUNT(*) FROM message WHERE finance_class IS NOT NULL) AS finance, "
            "(SELECT COUNT(*) FROM message WHERE finance_level = 'hoch') AS finance_high, "
            "(SELECT COUNT(*) FROM attachment) AS attachments, "
            "(SELECT COUNT(*) FROM mbox_file) AS files").fetchone()
