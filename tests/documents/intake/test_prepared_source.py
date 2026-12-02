"""A source that brings its own finished transcription result (IntakeSource.prepared - a document cut out
of scanner feeds): stored without any transcriber call, no cost in the preview, every other rule as for
any source (known, removed earlier, twin, local refusal), the chunk label, scan note and scan provenance
land in the sidecar and the index."""
import datetime as dt
import io
from decimal import Decimal

from documents.intake.intake_case import IntakeCase
from documents.intake.scan_pdf_writer import ScanPdfWriter
from papierkram.app_context import AppContext
from papierkram.cli.output import Output
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.intake.intake import Intake
from papierkram.documents.intake.intake_error import IntakeError
from papierkram.documents.intake.intake_file_result import IntakeFileResult
from papierkram.documents.intake.intake_presets import IntakePresets
from papierkram.documents.intake.intake_source import IntakeSource
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage
from support.fake_transcriber import FakeTranscriber

SCANNED = dt.datetime(2026, 12, 1, 10, 15, 0)


class PreparedSourceTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.staging = self.tmp / "ablage"

    def ctx(self) -> AppContext:
        ctx = AppContext(DataDir(self.data), Output(io.StringIO(), io.StringIO()), key_backend=self.keyring)
        self.addCleanup(ctx.close)
        return ctx

    def scan(self, name: str, marker: str = "a") -> object:
        """a staged PDF without text layer (an image per page), different bytes per marker"""
        path = ScanPdfWriter().write(self.staging / name, [((), 1.0), ((), 1.0)])
        path.write_bytes(path.read_bytes() + f"\n% {marker}\n".encode())
        return path

    @staticmethod
    def prepared(**overrides):
        usage = TranscriptionUsage("claude-opus-5-5", 9000, 3000)
        values = dict(text="<!-- Seite 1 -->\n\nErfundene Rechnung\n\n<!-- Seite 2 -->\n\nRückseite\n", seiten=2,
                      modell="claude-opus-5-5", prompt_version=3, input_tokens=9000, output_tokens=3000,
                      usage_detail=usage)
        values.update(overrides)
        return FakeTranscriber.result(**values)

    def source(self, path, **kw) -> IntakeSource:
        values = dict(prepared=self.prepared(), provenance=Provenance.scan("Scan2026-12-01_101500.pdf", "3-4", SCANNED),
                      more_provenance=(Provenance.scan("Scan2026-12-01_102000.pdf", "1", SCANNED),),
                      presets=IntakePresets(bereich=" V1 ", bereich_text="Vogler Ordner",
                                            scan_hinweis="Seite 3 fehlt vermutlich"),
                      original_name="Scan-Stapel D1.pdf")
        values.update(kw)
        return IntakeSource(path, IntakeSource.FILE, **values)

    def run_intake(self, sources, **kw):
        return Intake(self.ctx(), today=dt.date(2026, 12, 2), **kw).run(sources)

    def test_stored_without_any_transcriber_call(self):
        path = self.scan("d1.pdf")
        report = self.run_intake([self.source(path)])
        result = report.results[0]
        self.assertEqual(result.status, IntakeFileResult.STORED, result.reason)
        self.assertEqual((self.api.requests, self.local.requests, self.create_calls), ([], [], []))
        self.assertIsNone(result.cost_usd)              # paid by whoever made it, not by this run
        h = self.sidecar(self.sha(path)).header
        self.assertEqual((h.bereich, h.bereich_text, h.bereich_offen, h.scan_hinweis),
                         ("V1", "Vogler Ordner", False, "Seite 3 fehlt vermutlich"))
        self.assertEqual([p.art for p in h.herkunft], ["scan", "scan"])
        self.assertEqual((h.herkunft[0].pfad, h.herkunft[0].seiten, h.herkunft[0].geaendert),
                         ("Scan2026-12-01_101500.pdf", "3-4", SCANNED))
        t = h.transkription
        self.assertEqual((t.quelle, t.modell, t.prompt_version, t.input_tokens, t.output_tokens),
                         ("api", "claude-opus-5-5", 3, 9000, 3000))
        self.assertIsNotNone(t.kosten_usd)
        self.assertEqual((h.titel, h.seiten, h.textabdruck), ("Rechnung Beispiel", 2, ""))
        self.assertIn("Rückseite", self.sidecar(self.sha(path)).text)
        rows = self.rows("SELECT chunk, chunk_text, chunk_open, scan_note FROM document")
        self.assertEqual(rows, [("V1", "Vogler Ordner", 0, "Seite 3 fehlt vermutlich")])
        origins = self.rows("SELECT kind, path, attachment, modified_at FROM document_origin ORDER BY position")
        self.assertEqual(origins, [("scan", "Scan2026-12-01_101500.pdf", "3-4", "2026-12-01T10:15:00"),
                                   ("scan", "Scan2026-12-01_102000.pdf", "1", "2026-12-01T10:15:00")])
        self.assertTrue(path.exists())                  # remove_after False: the staged file stays

    def test_open_label(self):
        path = self.scan("d2.pdf")
        report = self.run_intake([self.source(path, presets=IntakePresets(bereich_offen=True))])
        self.assertEqual(report.results[0].status, IntakeFileResult.STORED, report.results[0].reason)
        self.assertTrue(self.sidecar(self.sha(path)).header.bereich_offen)
        self.assertEqual(self.rows("SELECT chunk_open FROM document"), [(1,)])

    def test_dry_run_shows_it_new_without_cost_and_needs_no_key(self):
        path = self.scan("d1.pdf")
        report = self.run_intake([self.source(path)], dry_run=True)
        r = report.results[0]
        self.assertEqual((r.preview, r.estimated_usd, r.reason), (IntakeFileResult.P_NEW, None, None))
        self.assertEqual((self.api.requests, self.create_calls, self.store_files()), ([], [], []))

    def test_limit_and_budget_do_not_count_it(self):
        path = self.scan("d1.pdf")
        report = self.run_intake([self.source(path)], limit=0, budget=Decimal(0))
        self.assertEqual(report.results[0].status, IntakeFileResult.STORED, report.results[0].reason)

    def test_known_removed_and_twin_behave_as_for_any_source(self):
        path = self.scan("d1.pdf")
        twin = self.staging / "d1_kopie.pdf"
        twin.write_bytes(path.read_bytes())
        report = self.run_intake([self.source(path), self.source(twin)])
        self.assertEqual([r.status for r in report.results], [IntakeFileResult.STORED, IntakeFileResult.KNOWN])
        again = self.run_intake([self.source(path)])
        self.assertEqual(again.results[0].status, IntakeFileResult.KNOWN)
        self.run_ok("dokumente", "entfernen", self.sha(path)[:8], "--ja", "--grund", "Test")
        removed = self.run_intake([self.source(path)])
        self.assertTrue(removed.results[0].removed)
        self.assertEqual([f for f in self.store_files() if f.endswith(".pdf")], [])
        self.assertEqual(self.api.requests, [])

    def test_an_api_result_for_a_local_source_is_refused(self):
        for kw in ({"local": True}, {}):
            with self.subTest(kw=kw):
                path = self.scan("lokal.pdf", marker=str(kw)) if kw else self.put(
                    self.local_zone / "scan.pdf", self.scan("x.pdf", marker="zone").read_bytes())
                report = self.run_intake([self.source(path, **kw)])
                r = report.results[0]
                self.assertEqual(r.status, IntakeFileResult.FAILED)
                self.assertIn("bringt eine Abschrift der API mit, ist aber lokal", r.reason)
        self.assertEqual(self.store_files(), [])

    def test_a_local_prepared_result_is_fine_for_a_local_source(self):
        path = self.scan("lokal.pdf")
        result = self.prepared(quelle="lokal", modell="", prompt_version=0, input_tokens=0, output_tokens=0,
                               usage_detail=None)
        report = self.run_intake([self.source(path, local=True, prepared=result)])
        self.assertEqual(report.results[0].status, IntakeFileResult.STORED, report.results[0].reason)
        h = self.sidecar(self.sha(path)).header
        self.assertEqual((h.nur_lokal, h.transkription.quelle, h.transkription.kosten_usd), (True, "lokal", None))
        self.assertEqual(self.local.requests, [])

    def test_presets_refuse_open_together_with_a_label(self):
        with self.assertRaises(IntakeError):
            IntakePresets(bereich="V1", bereich_offen=True)
