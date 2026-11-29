"""Fixes after the archive review (commit 027bdae), intake side: anything below lokal/ stays local
(B1), nothing inside the archive is taken in again or deleted (B2), one unexpected exception fails
only its file (M2), the takeover never merges back into a corrected sidecar (M7), unused calls are
paid for (M8), deadlines before the intake day (M5), the model cannot tick off (M12)."""
import datetime as dt
import json
from unittest import mock

from documents.intake.intake_case import TODAY, IntakeCase
from finanzanalyse.core.data_dir import DataDir
from finanzanalyse.db.database import Database
from finanzanalyse.documents.archive.archive_repository import ArchiveRepository
from finanzanalyse.documents.archive.deadline_list import DeadlineList
from finanzanalyse.documents.intake.file_inspection import FileInspection
from finanzanalyse.documents.intake.intake_source import IntakeSource
from finanzanalyse.documents.intake.source_collector import SourceCollector
from finanzanalyse.documents.intake.source_location import SourceLocation
from finanzanalyse.documents.intake.source_release import SourceRelease
from finanzanalyse.documents.transcription.errors import ApiAuthenticationError, TranscriptionTruncatedError
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from support.fake_transcriber import FakeTranscriber

AKTE = "versicherung/beispiel_kfz"
OTHER = "versicherung/andere_kfz"


class LocalZoneTest(IntakeCase):
    def test_a_file_deep_below_lokal_never_reaches_the_api(self):
        self.akte(AKTE)
        deep = self.put(self.local_zone / "steuer" / "bescheid.txt", "Erfundener Steuerbescheid.\n")
        deeper = self.put(self.local_zone / "a" / "b" / "brief.txt", "Erfundener Brief.\n")
        odd = str(self.local_zone / ".." / "LOKAL" / "steuer" / ".." / "a" / "b" / "brief.txt")
        self.run_ok("dokumente", "intake", str(deep))
        self.run_ok("akten", "add", odd, "--akte", AKTE)
        self.assertEqual(self.api_names(), [])
        self.assertEqual(sorted(r.file_name for r in self.local.requests), ["bescheid.txt", "brief.txt"])
        for path in (deep, deeper):
            header = self.sidecar(self.sha(path)).header
            self.assertTrue(header.nur_lokal)
            self.assertEqual(header.transkription.quelle, "lokal")

    def test_the_last_gate_refuses_a_lokal_path_routed_to_the_api(self):
        secret = self.put(self.local_zone / "steuer" / "bescheid.txt", "Erfundener Steuerbescheid.\n")
        wrong = IntakeSource(secret, IntakeSource.FILE, local=False)          # a future caller's mistake
        with mock.patch.object(SourceCollector, "files", return_value=[wrong]):
            out, _ = self.run_fails("dokumente", "intake", str(secret))
        self.assertIn("bescheid.txt: liegt unter inbox/dokumente/lokal/ und darf nicht an die API", out)
        self.assertEqual((self.api_names(), self.store_files()), ([], []))
        self.assertTrue(secret.exists())


class ArchiveSourceTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.akte(AKTE)
        self.drop("brief.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake")
        self.doc = self.store.find(self.sha(b"Erfundener Brief.\n"))

    def test_a_source_inside_the_archive_is_refused_and_kept(self):
        for argv in (("akten", "add", str(self.doc.original_path), "--akte", AKTE, "--verschieben"),
                     ("dokumente", "intake", str(self.doc.original_path))):
            with self.subTest(argv=argv[:2]):
                out, err = self.run_fails(*argv)
                self.assertIn("liegt schon im Archiv", out + err)
                self.assertIn("finanz dokumente akte", out + err)
                self.assertTrue(self.doc.original_path.is_file())

    def test_release_never_deletes_the_stored_original_itself(self):
        # explicit_move: even a caller that asked for a delete outside the inbox never deletes the original
        source = IntakeSource(self.doc.original_path, IntakeSource.FILE, remove_after=True, explicit_move=True)
        db = Database(self.data / "finanz.db")
        try:
            release = SourceRelease(ArchiveRepository(db), SourceLocation(DataDir(self.data)))
            removed = release.release(source, self.doc, self.doc.sha256)
        finally:
            db.close()
        self.assertFalse(removed)
        self.assertTrue(self.doc.original_path.is_file())


class UnexpectedErrorTest(IntakeCase):
    def test_one_unexpected_exception_fails_only_its_file(self):
        for name in ("a.txt", "b.txt", "c.txt"):
            self.drop(name, f"Erfundener Brief {name}.\n")
        self.api.results["b.txt"] = ValueError("kaputt")
        out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("3 Datei(en): 2 neu im Archiv, 1 fehlgeschlagen", out)
        self.assertIn("b.txt: unerwarteter Fehler ValueError: kaputt", out)
        self.assertIn("Kosten: 2000 Eingabe-", out)
        self.assertTrue((self.zone / "b.txt").exists())
        self.assertFalse((self.zone / "a.txt").exists() or (self.zone / "c.txt").exists())
        log = (self.data / "finanzanalyse.log").read_text(encoding="utf-8")
        self.assertIn("Traceback", log)
        self.assertIn("ValueError: kaputt", log)

    def test_an_exception_in_the_first_pass_fails_only_its_file(self):
        self.drop("gut.txt", "Erfundener guter Brief.\n")
        self.drop("schlecht.txt", "Erfundener schlechter Brief.\n")
        real = FileInspection.of

        def inspect(path, api):
            if path.name == "schlecht.txt":
                raise TypeError("'NoneType' object is not subscriptable")
            return real(path, api=api)

        with mock.patch.object(FileInspection, "of", side_effect=inspect):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("schlecht.txt: unerwarteter Fehler TypeError", out)
        self.assertEqual(self.api_names(), ["gut.txt"])


class RefusedKeyTest(IntakeCase):
    def test_a_refused_key_stops_the_run_and_keeps_what_was_stored(self):
        for name in ("a.txt", "b.txt", "c.txt"):
            self.drop(name, f"Erfundener Brief {name}.\n")
        where = "CLAUDE_API_KEY in C:/erfunden/repo/.env"
        self.api.results["b.txt"] = ApiAuthenticationError(
            f"b.txt: die API lehnt den Schlüssel ab (401) - Lauf abgebrochen, kein weiterer Aufruf; der "
            f"Schlüssel wird erwartet als {where}", status=401)
        out, err = self.run_fails("dokumente", "intake", "--parallel", "1")
        self.assertEqual(self.api_names(), ["a.txt", "b.txt"], "no call after the refusal")
        self.assertIn("Lauf abgebrochen: b.txt: die API lehnt den Schlüssel ab (401)", err)
        self.assertIn(where, err)
        self.assertIn("c.txt: nicht versucht", out)
        self.assertFalse((self.zone / "a.txt").exists())
        self.assertTrue((self.zone / "b.txt").exists() and (self.zone / "c.txt").exists())
        self.assertEqual(len(self.indexed()), 1)


class PaidFailureTest(IntakeCase):
    def test_tokens_of_an_unused_answer_count(self):
        self.drop("lang.txt", "Erfundener langer Brief.\n")
        self.drop("kurz.txt", "Erfundener kurzer Brief.\n")
        error = TranscriptionTruncatedError("lang.txt: Grenze erreicht")
        self.api.results["lang.txt"] = error.with_usage(TranscriptionUsage("claude-sonnet-5-5", 9000, 64000))
        code, out, _ = self.finanz("dokumente", "intake", "--json")
        self.assertEqual(code, 1)
        report = json.loads(out[:out.rindex("}") + 1])
        lang = next(f for f in report["dateien"] if f["quelle"].endswith("lang.txt"))
        self.assertEqual((lang["status"], lang["output_tokens"]), ("fehlgeschlagen", 64000))
        self.assertEqual(report["kosten"]["output_tokens"], 64000 + 500)
        self.assertGreater(float(report["kosten"]["usd"]), 0.64)


class TakeoverRerunTest(IntakeCase):
    def test_a_second_takeover_keeps_gunnars_corrections_and_calls_nothing(self):
        self.akte(AKTE)
        self.akte(OTHER)
        source = self.put(self.akten / AKTE / "dokumente" / "2025-01-01_rechnung_beitrag-2025.txt",
                          "Erfundene Rechnung.\n")
        self.run_ok("dokumente", "uebernehmen")
        sha = self.sha(source)
        self.assertEqual((self.sidecar(sha).header.akten, self.sidecar(sha).header.tags[:1]), ((AKTE,), ("rechnung",)))
        self.run_ok("dokumente", "akte", sha[:8], OTHER)
        self.run_ok("dokumente", "akte", sha[:8], AKTE, "--entfernen")
        self.run_ok("dokumente", "tag", "remove", sha[:8], "rechnung")
        before = self.store.find(sha).sidecar_path.read_bytes()
        calls = len(self.api.requests)
        out = self.run_ok("dokumente", "uebernehmen")
        self.assertIn("schon im Archiv", out)
        self.assertEqual(self.store.find(sha).sidecar_path.read_bytes(), before)
        self.assertEqual(len(self.api.requests), calls)

    def test_the_same_file_in_two_akten_gets_both_and_a_removal_by_hand_stays(self):
        self.akte(AKTE)
        self.akte(OTHER)
        name = "2025-01-01_police_beispiel.txt"
        self.put(self.akten / AKTE / "dokumente" / name, "Erfundene Police.\n")
        self.put(self.akten / OTHER / "dokumente" / name, "Erfundene Police.\n")
        self.run_ok("dokumente", "uebernehmen")
        sha = self.sha(b"Erfundene Police.\n")
        self.assertEqual(set(self.sidecar(sha).header.akten), {AKTE, OTHER})
        self.assertEqual(len(self.api.requests), 1)
        self.run_ok("dokumente", "akte", sha[:8], OTHER, "--entfernen")
        before = self.store.find(sha).sidecar_path.read_bytes()
        self.run_ok("dokumente", "uebernehmen")
        self.assertEqual(self.store.find(sha).sidecar_path.read_bytes(), before)
        self.assertEqual(len(self.api.requests), 1)

    def test_explicit_presets_of_this_command_are_still_added(self):
        self.akte(AKTE)
        brief = self.put(self.outside / "brief.txt", "Erfundener Brief.\n")     # copied, stays
        self.run_ok("dokumente", "intake", str(brief))
        self.run_ok("dokumente", "intake", str(brief), "--akte", AKTE)
        self.assertEqual(self.sidecar(self.sha(b"Erfundener Brief.\n")).header.akten, (AKTE,))


class DeadlineAtIntakeTest(IntakeCase):
    def test_late_reminder_stays_open_old_deadline_is_named_lapsed_and_the_model_cannot_tick_off(self):
        late = TODAY - dt.timedelta(days=30)
        old = TODAY - dt.timedelta(days=DeadlineList.INTAKE_GRACE_DAYS + 30)
        self.api.results["mahnung.txt"] = FakeTranscriber.result(
            titel="Mahnung", faellig=late, betrag_cent=4200, tags=("mahnung", "Erledigt"))
        self.api.results["alt.txt"] = FakeTranscriber.result(titel="Alte Rechnung", faellig=old, tags=())
        self.drop("mahnung.txt", "Erfundene Mahnung.\n")
        self.drop("alt.txt", "Erfundene alte Rechnung.\n")
        out = self.run_ok("dokumente", "intake")
        self.assertIn("ÜBERFÄLLIG", out)
        self.assertIn("Bei Eingang schon verstrichen", out)
        self.assertNotIn("erledigt", [t.casefold() for t in self.sidecar(self.sha(b"Erfundene Mahnung.\n")).header.tags])
        open_ = self.run_ok("dokumente", "fristen")
        self.assertIn("ÜBERFÄLLIG", open_)
        self.assertIn("Mahnung", open_)
        self.assertNotIn("Alte Rechnung", open_)
        every = self.run_ok("dokumente", "fristen", "--alle")
        self.assertIn("bei Eingang verstrichen", every)
        self.assertNotIn("erledigt  ", every)
