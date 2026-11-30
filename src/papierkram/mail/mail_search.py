"""Runs a SearchQuery against mail_index.db (newest first)."""
from __future__ import annotations

import re
import sqlite3

from .mail_error import MailError
from .mail_index import MailIndex
from .repository import MailRepository
from .search_hit import SearchHit
from .search_query import SearchQuery


class MailSearch:
    DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

    def __init__(self, index: MailIndex):
        self.index = index
        self.repo = MailRepository(index)

    @staticmethod
    def fts_expression(text: str) -> str:
        """free words -> FTS5: every word required, quoted (so 'DA-X' or 'Kfz-Vers' are safe);
        a trailing * keeps prefix search"""
        terms = []
        for word in text.split():
            prefix = word.endswith("*")
            word = word.rstrip("*").replace('"', "")
            if word:
                terms.append(f'"{word}"' + ("*" if prefix else ""))
        if not terms:
            raise MailError(f"Suchtext {text!r} enthält keine Wörter")
        return " AND ".join(terms)

    def search(self, q: SearchQuery, with_attachments: bool = False) -> list[SearchHit]:
        where, params = [], []
        if q.text or q.fts:
            expr = " AND ".join(f"({e})" for e in ([self.fts_expression(q.text)] if q.text else [])
                                + ([q.fts] if q.fts else []))
            where.append("m.id IN (SELECT rowid FROM message_fts WHERE message_fts MATCH ?)")
            params.append(expr)
        if q.sender:
            where.append("(m.from_addr LIKE ? OR m.from_name LIKE ?)")
            params += [f"%{q.sender}%"] * 2
        if q.subject:
            where.append("m.subject LIKE ?")
            params.append(f"%{q.subject}%")
        for value, op, suffix in ((q.since, ">=", ""), (q.until, "<=", "T99")):
            if value:
                if not self.DATE.fullmatch(value):
                    raise MailError(f"Datum {value!r}: JJJJ-MM-TT erwartet")
                where.append(f"m.date {op} ?")
                params.append(value + suffix)
        if q.has_attachment or q.attachment_type:
            where.append("m.attachment_count > 0")
        if q.attachment_type:
            t = q.attachment_type.lower().lstrip(".")   # same rule as AttachmentInfo.matches_type
            where.append("EXISTS (SELECT 1 FROM attachment a WHERE a.message_id = m.id AND "
                         "(lower(a.content_type) LIKE ? OR lower(a.filename) LIKE ?))")
            params += [f"%{t}%", f"%.{t}"]
        if q.finance or q.finance_class or q.finance_level:
            where.append("m.finance_class IS NOT NULL")
        if q.finance_class:
            where.append("m.finance_class = ?")
            params.append(q.finance_class)
        if q.finance_level:
            where.append("m.finance_level = ?")
            params.append(q.finance_level)
        if q.new_since:
            where.append("m.indexed_at > ?")
            params.append(q.new_since)
        if q.new_window_from:
            where.append("(m.date IS NULL OR m.date >= ?)")
            params.append(q.new_window_from)
        copy_filter, copy_params = ["c.message_id = m.id"], []
        if not q.include_deleted:
            copy_filter.append("c.deleted = 0")
        if q.account:
            copy_filter.append("f.account LIKE ?")
            copy_params.append(f"%{q.account}%")
        if q.folder:
            copy_filter.append("f.folder LIKE ?")
            copy_params.append(f"%{q.folder}%")
        where.append("EXISTS (SELECT 1 FROM copy c JOIN mbox_file f ON f.id = c.file_id WHERE "
                     + " AND ".join(copy_filter) + ")")
        params += copy_params
        sql = ("SELECT m.* FROM message m WHERE " + " AND ".join(where)
               + " ORDER BY m.date DESC, m.id DESC LIMIT ?")
        params.append(max(1, q.limit))
        try:
            rows = self.index.conn.execute(sql, params).fetchall()
        except sqlite3.OperationalError as e:
            raise MailError(f"Suche fehlgeschlagen ({e}) - FTS-Ausdruck prüfen") from None
        return [self._hit(r, with_attachments) for r in rows]

    def hit(self, message_id: int, with_attachments: bool = True) -> SearchHit:
        row = self.repo.message(message_id)
        if row is None:
            raise MailError(f"Mail {message_id} gibt es im Index nicht")
        return self._hit(row, with_attachments)

    def _hit(self, row: sqlite3.Row, with_attachments: bool) -> SearchHit:
        copies = self.repo.copies_of_message(row["id"])
        first = copies[0] if copies else None
        hit = SearchHit(
            id=row["id"], date=row["date"], account=first["account"] if first else "",
            folder=first["folder"] if first else "", from_name=row["from_name"], from_addr=row["from_addr"],
            subject=row["subject"], size=row["size"], attachment_count=row["attachment_count"],
            finance_class=row["finance_class"], finance_level=row["finance_level"],
            finance_reason=row["finance_reason"], finance_signals=row["finance_signals"],
            message_id=row["message_key"], deleted=bool(first is None or first["deleted"]))
        if with_attachments:
            hit.attachments = [{"position": a["position"], "filename": a["filename"],
                                "content_type": a["content_type"], "size": a["size"]}
                               for a in self.repo.attachments(row["id"])]
        return hit
