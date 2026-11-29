"""Scale sanity for the paged views: 1,500 invented documents (versions, tags, Akten, origins, deadlines,
transcripts of a few KB) written straight into the index. Statistics and a result page must be right
(checked against a brute-force count over the loaded papers) and must not read any transcript besides
the page's excerpts. Timings are logged; the bounds asserted are generous on purpose (no flaky test)."""
import datetime as dt
import hashlib
import logging
import random
import time
from pathlib import Path
from unittest import mock

from documents.archive.archive_case import ArchiveCase, info
from documents.archive.test_tag_service import CATALOG
from finanzanalyse.documents.archive.archive_index_tables import ArchiveIndexTables
from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.archive.archive_statistics import ArchiveStatistics
from finanzanalyse.documents.archive.deadline_list import DeadlineList
from finanzanalyse.documents.archive.document_header import DocumentHeader
from finanzanalyse.documents.archive.paper_deadline import PaperDeadline
from finanzanalyse.documents.archive.paper_filter import PaperFilter
from finanzanalyse.documents.archive.paper_query import PaperQuery
from finanzanalyse.documents.archive.provenance import Provenance
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.stored_document import StoredDocument
from finanzanalyse.documents.versions.sender_key import SenderKey

log = logging.getLogger("tests.documents.paper_scale")

COUNT = 1500
TODAY = dt.date(2026, 11, 29)
WORDS = ("Rechnung Betrag Kunde Vertrag Zeitraum Leistung Abschlag Zahlung Konto Hinweis Datenschutz Service "
         "Tarif Grundpreis Verbrauch Zähler Ablesung Gutschrift Erstattung Beitrag Versicherung Schaden Police "
         "Fahrzeug Wohnung Miete Nebenkosten Heizung Wasser Müll Steuer Bescheid Einspruch Frist").split()
SENDERS = [f"Erfundene Firma {i} GmbH" for i in range(30)] + [f"Erfundene Firma {i} AG" for i in range(10)] + [""]
TAGS = ("rechnung", "mahnung", "pflanzen", "firma", "erledigt", "vertrag", "steuer", "haus", "auto")
AKTEN = ("haus/strom", "haus/wasser", "auto/kfz", "steuer/2025", "versicherung/hausrat")


class PaperScaleTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        rng = random.Random(4711)
        tables = ArchiveIndexTables(self.db)
        self.rare = set()          # ids whose text has the rare word
        previous = None
        with self.db.transaction():
            for n in range(COUNT):
                sha = hashlib.sha256(f"erfunden-{n}".encode()).hexdigest()
                version_of = previous if n % 20 == 19 and previous else ""
                body = " ".join(rng.choice(WORDS) for _ in range(450))
                if n % 7 == 0:
                    body += " Quittungsnummer Q-" + str(n)
                    self.rare.add(sha)
                received = dt.date(2020, 1, 1) + dt.timedelta(days=rng.randrange(2500))
                header = DocumentHeader(
                    id=sha, original=f"scan_{n}.pdf", eingang=received, transkription=info(),
                    datum=received - dt.timedelta(days=rng.randrange(20)) if n % 9 else None,
                    absender=rng.choice(SENDERS), titel=f"Erfundenes Schreiben {n}",
                    zusammenfassung="Erfundene Zusammenfassung.", tags=tuple(rng.sample(TAGS, rng.randrange(4))),
                    akten=tuple(rng.sample(AKTEN, rng.randrange(2))), seiten=rng.randrange(1, 6),
                    faellig=received + dt.timedelta(days=rng.randrange(-30, 400)) if n % 3 == 0 else None,
                    frist=received + dt.timedelta(days=rng.randrange(400)) if n % 5 == 0 else None,
                    handlungsbedarf="erfunden prüfen" if n % 11 == 0 else "", fassung_von=version_of,
                    herkunft=((Provenance(Provenance.INBOX, pfad=f"s{n}.pdf"),) if n % 4 == 0 else
                              (Provenance(Provenance.FILE, pfad=f"C:/erfunden/{n}.pdf"),) if n % 4 == 1 else ()))
                path = f"dokumente/{received.year}/{received:%Y-%m-%d}_schreiben-{n}_{sha[:8]}.pdf"
                tables.insert(StoredDocument(Sidecar(header, body), Path("x.md"), Path("x.pdf"), path, "0" * 64), 1000)
                if not version_of:
                    previous = sha
        self.repo_ = ArchiveRepository(self.db)
        self.timings: dict[str, float] = {}

    def timed(self, name, call):
        start = time.perf_counter()
        result = call()
        self.timings[name] = time.perf_counter() - start
        return result

    def test_statistics_and_pages_are_right_and_read_no_transcript(self):
        repo = self.repo_
        statements = []
        self.db.connection.set_trace_callback(statements.append)
        self.addCleanup(self.db.connection.set_trace_callback, None)
        stats = ArchiveStatistics(repo, CATALOG)
        query = PaperQuery(repo, CATALOG)
        with mock.patch.object(ArchiveRepository, "transcripts", autospec=True) as transcripts, \
                mock.patch.object(ArchiveRepository, "papers", autospec=True) as papers_loaded, \
                mock.patch.object(ArchiveRepository, "all", autospec=True) as all_loaded:
            totals = self.timed("totals", stats.totals)
            years = self.timed("by_year", stats.by_year)
            tags = self.timed("by_tag", stats.by_tag)
            senders = self.timed("by_sender", stats.by_sender)
            akten = self.timed("by_akte", stats.by_akte)
            origins = self.timed("by_origin", stats.by_origin)
            newest = self.timed("newest", stats.newest)
            first = self.timed("page_list", lambda: query.run(limit=25, today=TODAY))
            filtered = self.timed("page_filter", lambda: query.run(tags=["rechnung"], limit=25, today=TODAY,
                                                                   paper_filter=PaperFilter(origin="eingang")))
            searched = self.timed("page_text", lambda: query.run("Quittungsnummer", limit=25, today=TODAY))
            searched_dated = self.timed("page_text_date", lambda: query.run("Quittungsnummer", sort="date_desc",
                                                                            limit=25, offset=50, today=TODAY))
            broad = self.timed("page_text_broad", lambda: query.run("Rechnung Betrag", limit=25, today=TODAY))
            stated = self.timed("page_state", lambda: query.run(state="offen", limit=25, today=TODAY))
            deadlines = self.timed("open_deadlines", lambda: repo.open_deadlines(TODAY))
        transcripts.assert_not_called()
        papers_loaded.assert_not_called()
        all_loaded.assert_not_called()
        self.db.connection.set_trace_callback(None)
        for sql in statements:
            if "document_fts" in sql and "body" in sql:
                self.assertIn("sha256 IN", sql, "only the page's excerpts may read transcript text")
        log.info("scale timings (%d documents): %s", COUNT,
                 ", ".join(f"{k} {v * 1000:.0f} ms" for k, v in self.timings.items()))
        for name, seconds in self.timings.items():
            self.assertLess(seconds, 10, name)

        # correctness against brute force over every loaded paper
        papers = repo.papers()
        self.assertEqual((totals.papers, totals.files, totals.versions), (len(papers), COUNT, COUNT - len(papers)))
        self.assertEqual(totals.pages, sum(p.pages or 0 for p in papers))
        self.assertEqual(sum(f.count for f in years), len(papers))
        self.assertEqual({f.key: f.count for f in tags},
                         {k: sum(1 for p in papers if k in p.paper_tag_keys) for k in {k for p in papers
                                                                                     for k in p.paper_tag_keys}})
        self.assertEqual(sum(f.count for f in senders), sum(1 for p in papers if SenderKey.of(p.sender)))
        self.assertEqual({f.key: f.count for f in akten},
                         {a: sum(1 for p in papers if a in p.paper_akten) for a in {a for p in papers for a in p.paper_akten}})
        kinds = lambda p: {o.art for m in p.members for o in m.origins}
        self.assertEqual({f.key: f.count for f in origins},
                         {**{k: sum(1 for p in papers if k in kinds(p)) for k in ("eingang", "datei")},
                          "ohne": sum(1 for p in papers if not kinds(p))})
        self.assertEqual([d.sha256 for d in newest],
                         [p.sha256 for p in sorted(papers, key=lambda p: (p.received_on, p.path), reverse=True)][:10])
        by_date = [p.sha256 for p in reversed(papers)]
        self.assertEqual((first.total, [h.document.sha256 for h in first.hits]), (len(papers), by_date[:25]))
        wanted = [p.sha256 for p in reversed(papers) if "rechnung" in p.paper_tag_keys and "eingang" in kinds(p)]
        self.assertEqual((filtered.total, [h.document.sha256 for h in filtered.hits]), (len(wanted), wanted[:25]))
        rare_papers = {p.sha256 for p in papers if any(m.sha256 in self.rare for m in p.members)}
        self.assertEqual(searched.total, len(rare_papers))
        self.assertTrue(all(h.document.sha256 in rare_papers and h.snippet_parts for h in searched.hits))
        self.assertEqual([h.document.sha256 for h in searched_dated.hits],
                         [s for s in by_date if s in rare_papers][50:75])
        self.assertEqual(broad.total, len(papers))
        open_papers = [p.sha256 for p in reversed(papers) if PaperDeadline.of(p, TODAY).matches("offen")]
        self.assertEqual((stated.total, [h.document.sha256 for h in stated.hits]), (len(open_papers), open_papers[:25]))
        self.assertEqual(deadlines, DeadlineList.of(papers, TODAY))

    def test_paging_through_everything(self):
        query = PaperQuery(self.repo_, CATALOG)
        seen, offset = [], 0
        while True:
            page = query.run("Quittungsnummer", sort="date_asc", offset=offset, limit=100, today=TODAY)
            if not page.hits:
                break
            seen += [h.document.sha256 for h in page.hits]
            offset += 100
        self.assertEqual(len(seen), page.total)
        self.assertEqual(len(set(seen)), len(seen), "each paper once")
