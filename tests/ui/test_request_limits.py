"""Limits of one request against the archive (security review, finding 1): a crafted transcript (one short word
20,000 times) costs its excerpt, not the search; q at most 200 characters and 12 distinct words; the database
time of a request is bounded (QueryDeadline -> 503, connection closed, nothing locked, the thread free again);
the duplicates job's connection stops on cancel. Invented data only."""
import json
import sqlite3
import time
from unittest import mock
from urllib.parse import quote

from finanzanalyse.documents.versions.version_listing import VersionListing
from finanzanalyse.ui.archive_reader import ArchiveReader
from finanzanalyse.ui.duplicates_job import DuplicatesJob
from finanzanalyse.ui.query_deadline import QueryDeadline
from finanzanalyse.ui.read_only_connection import ReadOnlyConnection
from ui.ui_case import UiCase

CRAFTED = " ".join(["a"] * 20_000)
# about a second of SQLite work without any table: a statement only a deadline or a cancel ends early
SLOW = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 50000000) SELECT count(*) FROM n"


class LimitsCase(UiCase):
    def get(self, path: str, **params):
        if params:
            path += "?" + "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params.items())
        status, _, body = self.request(path)
        return status, json.loads(body.decode("utf-8"))


class CraftedTranscriptTest(LimitsCase):
    def setUp(self):
        super().setUp()
        self.crafted = self.put(b"erfunden lang", slug="lang", name="Lang.pdf", titel="Langer Text", text=CRAFTED)
        self.normal = self.put(b"erfunden normal", slug="normal", name="Normal.pdf", titel="Normaler Brief",
                               text="Ein ganz normaler Brief mit a und b.")
        self.index().refresh()
        self.start_server()

    def test_the_search_answers_quickly_and_other_hits_keep_their_excerpt(self):
        for q in ("a", " ".join(["a"] * 50), "a zzz"):
            started = time.monotonic()
            status, data = self.get("/api/dokumente", q=q)
            self.assertLess(time.monotonic() - started, 2.0, q)
            self.assertEqual(status, 200, q)
            hits = {t["id"]: t for t in data["treffer"]}
            self.assertEqual(set(hits), {self.crafted.sha256, self.normal.sha256}, q)
            self.assertIsNone(hits[self.crafted.sha256]["ausschnitt"])
            self.assertIn({"text": "a", "treffer": True}, hits[self.normal.sha256]["ausschnitt"])

    def test_q_longer_than_200_characters_is_refused(self):
        status, data = self.get("/api/dokumente", q="b" * 200)
        self.assertEqual(status, 200)
        status, data = self.get("/api/dokumente", q="b" * 201)
        self.assertEqual(status, 400)
        self.assertIn("zu lang", data["fehler"])

    def test_more_than_12_distinct_words_are_refused(self):
        status, data = self.get("/api/dokumente", q=" ".join(f"w{n}" for n in range(12)))
        self.assertEqual(status, 200)
        status, data = self.get("/api/dokumente", q=" ".join(f"w{n}" for n in range(13)))
        self.assertEqual(status, 400)
        self.assertIn("höchstens 12 verschiedene Wörter", data["fehler"])


class SnippetBudgetRouteTest(LimitsCase):
    def test_a_spent_budget_answers_the_page_without_excerpts(self):
        for n in range(3):
            self.put(f"erfunden {n}".encode(), slug=f"b{n}", name=f"B{n}.pdf", text=f"Strom Nummer {n}")
        self.index().refresh()
        self.start_server(snippet_seconds=0)
        status, data = self.get("/api/dokumente", q="Strom")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["treffer"]), 3)
        self.assertTrue(all(t["ausschnitt"] is None for t in data["treffer"]))


class QueryDeadlineTest(LimitsCase):
    def test_the_deadline_stops_a_statement(self):
        connection = ReadOnlyConnection(self.ctx.data_dir.db_path)
        self.addCleanup(connection.close)
        connection.interrupt_when(QueryDeadline(0.2).expired)
        started = time.monotonic()
        with self.assertRaises(sqlite3.OperationalError) as cm:
            connection.query(SLOW)
        self.assertLess(time.monotonic() - started, 1.0)
        self.assertTrue(ReadOnlyConnection.was_interrupted(cm.exception))
        self.assertFalse(ReadOnlyConnection.was_interrupted(sqlite3.OperationalError("no such table: x")))

    def test_an_interrupted_request_answers_503_and_leaves_nothing_behind(self):
        for n in range(30):
            self.put(f"erfunden {n}".encode(), slug=f"b{n}", name=f"B{n}.pdf", text=f"Strom Nummer {n}")
        self.index().refresh()
        db_path = self.ctx.data_dir.db_path
        self.start_server(query_seconds=0)
        for path in ("/api/dokumente", "/api/dokumente?q=Strom", "/api/uebersicht"):
            status, data = self.get(path)
            self.assertEqual(status, 503, path)
            self.assertTrue(data["fehler"].startswith("Die Anfrage dauert zu lange"), data)
        self.assertEqual(self.get("/api/app")[0], 200, "the thread is free again")
        deadline = time.monotonic() + 5
        while self.server.active_requests and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertEqual(self.server.active_requests, 0)
        writer = sqlite3.connect(db_path)
        self.addCleanup(writer.close)
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("CREATE TABLE schreibprobe (x)")
        writer.execute("COMMIT")
        self.assertEqual(writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0], 0, "no reader left")

    def test_without_an_interrupt_an_error_after_the_deadline_stays_what_it_is(self):
        reader = ArchiveReader(self.ctx.data_dir, QueryDeadline(0))
        with self.assertRaises(ValueError):
            with reader:
                raise ValueError("ein Fehler der Route")


class DuplicatesCancelTest(LimitsCase):
    def test_cancel_stops_a_running_statement_of_the_job(self):
        reader = ArchiveReader(self.ctx.data_dir, cancelled=lambda: True)
        with reader, self.assertRaises(sqlite3.OperationalError) as cm:
            reader.connection.query(SLOW)
        self.assertTrue(ReadOnlyConnection.was_interrupted(cm.exception))

    def test_a_job_cancelled_inside_a_query_ends_as_cancelled(self):
        self.ctx.close()
        job = DuplicatesJob(self.ctx.data_dir)

        def report(listing, progress=None):
            job._cancel.set()                       # what cancel() does when the server stops
            listing.repo.db.query(SLOW)
        with mock.patch.object(VersionListing, "report", report), self.assertLogs("finanzanalyse.ui", "INFO"):
            started = time.monotonic()
            self.assertTrue(job.start())
            job._thread.join(5)
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual((job.state.status, job.state.error), (DuplicatesJob.FAILED, DuplicatesJob.CANCELLED_TEXT))
