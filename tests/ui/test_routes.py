"""The phase-1 routes against a real server on an invented archive: /api/app, /api/nicht_aufgenommen,
/original/<id>; one read-only connection per request, closed again, and the database stays writable for a
'papierkram' run in another shell while the server runs."""
import datetime as dt
import json
import sqlite3
import unittest
from unittest import mock

from papierkram.documents.archive.archive_problem import ArchiveProblem
from papierkram.ui import archive_reader
from papierkram.ui.index_state import IndexState
from papierkram.ui.read_only_connection import ReadOnlyConnection
from ui.ui_case import UiCase


class CountingConnection(ReadOnlyConnection):
    opened = 0
    closed = 0

    def __init__(self, path):
        super().__init__(path)
        type(self).opened += 1

    def close(self):
        super().close()
        type(self).closed += 1


class RoutesTest(UiCase):
    def json(self, path: str):
        status, _, body = self.request(path)
        return status, json.loads(body.decode("utf-8"))

    # --- /api/app --------------------------------------------------------------------------------------
    def test_app_names_title_today_areas_and_index(self):
        self.start_server()
        status, data = self.json("/api/app")
        self.assertEqual(status, 200)
        self.assertEqual(data["titel"], "Unterlagen")
        self.assertEqual(data["heute"], "2026-11-29")
        self.assertEqual([a["key"] for a in data["bereiche"]],
                         ["uebersicht", "suche", "fristen", "dubletten", "nicht_aufgenommen"])
        self.assertEqual(data["bereiche"][3]["titel"], "Mögliche Dubletten")
        self.assertEqual(data["index"], {"aufgefrischt": "2026-11-29T10:00:00", "hinweis": None, "archivlauf": None,
                                         "probleme": 0, "versteckt": 0})

    def test_app_during_an_archive_run(self):
        state = IndexState(None, "Beim Start lief ein Archivlauf.", "'papierkram dokumente intake' (Prozess 1)")
        self.start_server(state)
        _, data = self.json("/api/app")
        self.assertIsNone(data["index"]["aufgefrischt"])
        self.assertEqual(data["index"]["archivlauf"], "'papierkram dokumente intake' (Prozess 1)")
        self.assertEqual(data["index"]["hinweis"], "Beim Start lief ein Archivlauf.")

    def test_app_rejects_parameters(self):
        self.start_server()
        status, data = self.json("/api/app?x=1")
        self.assertEqual(status, 400)
        self.assertIn("x", data["fehler"])

    # --- /api/nicht_aufgenommen --------------------------------------------------------------------------
    def test_not_filed_lists_the_index_problems_and_the_sources(self):
        problems = (ArchiveProblem("begleitdatei", "dokumente/2026/a_b_12345678.md", "Kopf kaputt <script>"),
                    ArchiveProblem("akte", "dokumente/2026/irgendwas.pdf", "Akte unbekannt"))
        self.start_server(IndexState(dt.datetime(2026, 11, 29, 9, 30), problems=problems))
        status, data = self.json("/api/nicht_aufgenommen")
        self.assertEqual(status, 200)
        self.assertEqual(data["index"]["aufgefrischt"], "2026-11-29T09:30:00")
        self.assertEqual(data["index"]["probleme"][0], {
            "art": "begleitdatei", "art_text": ArchiveProblem.KIND_LABELS["begleitdatei"],
            "pfad": "dokumente/2026/a_b_12345678.md", "text": "Kopf kaputt <script>", "versteckt": True})
        self.assertFalse(data["index"]["probleme"][1]["versteckt"])
        self.assertEqual((data["quellen"]["verfuegbar"], data["quellen"]["eintraege"]), (True, []))
        _, app = self.json("/api/app")
        self.assertEqual((app["index"]["probleme"], app["index"]["versteckt"]), (2, 1))
        self.assertEqual(app["nicht_aufgenommen"], {"gescheitert": 0})

    # --- /original/<id> --------------------------------------------------------------------------------
    def test_originals_by_type(self):
        cases = {"Scan.pdf": ("application/pdf", "inline"), "Foto.JPG": ("image/jpeg", "inline"),
                 "Bild.jpeg": ("image/jpeg", "inline"), "Bild.png": ("image/png", "inline"),
                 "Notiz.txt": ("text/plain; charset=utf-8", "inline"),
                 "Schriftwechsel.mailtext": ("text/plain; charset=utf-8", "inline"),
                 "Seite.html": ("application/octet-stream", "attachment"),
                 "Brief.docx": ("application/octet-stream", "attachment"),
                 **{n: ("application/octet-stream", "attachment") for n in (
                     "Seite.htm", "Daten.xml", "Bild.svg", "Tabelle.xlsx", "Termin.ics", "Liste.csv", "Paket.zip")}}
        docs = {}
        for i, name in enumerate(cases):
            content = f"erfundener Inhalt {i} von {name}".encode()
            docs[name] = (self.put(content, slug=f"beispiel-{i}", name=name), content)
        self.index().refresh()
        self.start_server()
        for name, (content_type, disposition) in cases.items():
            doc, content = docs[name]
            with self.subTest(name):
                status, headers, body = self.request(f"/original/{doc.sha256}")
                self.assertEqual(status, 200)
                self.assertEqual(body, content)
                self.assertEqual(self.header(headers, "Content-Type"), content_type)
                self.assertEqual(self.header(headers, "Content-Disposition"),
                                 f'{disposition}; filename="{doc.original_path.name}"')
                # the same strict policy for every type, PDF included (measured to render: SecurityHeaders)
                self.assertEqual(self.header(headers, "Content-Security-Policy"),
                                 "default-src 'none'; frame-ancestors 'self'")
                self.assertEqual(self.header(headers, "X-Content-Type-Options"), "nosniff")

    def test_unknown_or_missing_original_is_404_json(self):
        doc = self.put(b"erfunden fehlt gleich", name="Weg.pdf")
        self.index().refresh()
        self.start_server()
        status, data = self.json("/original/" + "0" * 64)
        self.assertEqual(status, 404)
        self.assertIn("Kein Dokument", data["fehler"])
        doc.original_path.unlink()
        status, data = self.json(f"/original/{doc.sha256}")
        self.assertEqual(status, 404)
        self.assertIn("fehlt", data["fehler"])

    def test_download_name_is_sanitised(self):
        from papierkram.ui.original_file import OriginalFile
        original = OriginalFile(self.tmp / 'a "b";\r\nX-Evil: 1 ä.pdf', "0" * 64)
        self.assertEqual(original.download_name, "a__b____X-Evil__1__.pdf")

    # --- connections -----------------------------------------------------------------------------------
    def test_one_read_only_connection_per_request_closed_again(self):
        doc = self.put(b"erfunden fuer die Verbindungen", name="Scan.pdf")
        self.index().refresh()
        CountingConnection.opened = CountingConnection.closed = 0
        with mock.patch.object(archive_reader, "ReadOnlyConnection", CountingConnection):
            self.start_server()
            for _ in range(3):
                self.assertEqual(self.request(f"/original/{doc.sha256}")[0], 200)
            self.assertEqual(self.request("/original/" + "1" * 64)[0], 404)
        self.assertEqual((CountingConnection.opened, CountingConnection.closed), (4, 4))

    def test_read_only_connection_cannot_write(self):
        conn = ReadOnlyConnection(self.ctx.data_dir.db_path)
        self.addCleanup(conn.close)
        self.assertFalse(hasattr(conn, "execute"))
        with self.assertRaises(sqlite3.OperationalError):
            conn.query("DELETE FROM document")

    def test_database_stays_writable_while_the_server_runs(self):
        doc = self.put(b"erfunden fuer die Sperre", name="Scan.pdf")
        self.index().refresh()
        self.start_server()
        for path in ("/api/app", f"/original/{doc.sha256}", "/api/nicht_aufgenommen", "/"):
            self.assertEqual(self.request(path)[0], 200, path)
        writer = sqlite3.connect(self.ctx.data_dir.db_path, timeout=0, isolation_level=None)
        self.addCleanup(writer.close)
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE document SET title = 'geändert' WHERE sha256 = ?", (doc.sha256,))
        writer.execute("COMMIT")
        busy, _, _ = writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        self.assertEqual(busy, 0, "a reader of the server still holds a snapshot")
        self.assertEqual(self.request(f"/original/{doc.sha256}")[0], 200)


if __name__ == "__main__":
    unittest.main()
