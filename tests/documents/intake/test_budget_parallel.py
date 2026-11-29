"""Budget, parallel calls, back-off and the stops of a run (design 'Quellen' 2.6). Deterministic:
no real sleep (the back-off records its sleeps), concurrency proven with barriers and events of
ScriptedTranscriber. Invented data only."""
import datetime as dt
import json
import threading
from decimal import Decimal
from unittest import mock

from documents.intake.intake_case import IntakeCase
from documents.intake.scripted_transcriber import COST_ONE_PAGE, ScriptedTranscriber
from finanzanalyse.documents.archive.document_store import DocumentStore
from finanzanalyse.documents.intake.cost_estimate import CostEstimate
from finanzanalyse.documents.intake.retrying_transcriber import RetryingTranscriber
from finanzanalyse.documents.intake.run_budget import RunBudget
from finanzanalyse.documents.transcription.errors import (ApiAuthenticationError, ApiCallError,
                                                          TranscriptionTruncatedError)
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage
from support.fake_transcriber import FakeTranscriber

PAGE = CostEstimate("claude-sonnet-5-5").default_per_page        # 0.0219 USD


class ParallelCase(IntakeCase):
    def setUp(self):
        super().setUp()
        self.api = ScriptedTranscriber()

    def files(self, count: int) -> list:
        return [self.put(self.outside / f"t{n}.txt", f"Erfundener Brief Nummer {n}.\n") for n in range(count)]

    def intake(self, *extra) -> tuple[int, str, str]:
        return self.finanz("dokumente", "intake", str(self.outside), *extra)

    def statuses(self, out: str) -> dict:
        data = json.loads(out[:out.rindex("}") + 1])
        return {f["quelle"].replace("\\", "/").rsplit("/", 1)[-1]: f["status"] for f in data["dateien"]}


class BudgetTest(ParallelCase):
    def assert_stops_at_t2(self, parallel: str):
        self.files(5)
        code, out, _ = self.intake("--budget", "0.05", "--parallel", parallel)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(self.api.calls), ["t0.txt", "t1.txt"], "2 x 0.0219 fit, a third would not")
        self.assertIn("3 warten (Budget)", out)
        self.assertIn("Budget 0,05 USD erreicht nach 2 Aufruf(en) für 0,04 USD; die nächste Datei t2.txt", out)
        code, out, _ = self.intake("--json")                  # the next run continues where this one stopped
        self.assertEqual(self.statuses(out), {"t0.txt": "schon im Archiv", "t1.txt": "schon im Archiv",
                                              "t2.txt": "gespeichert", "t3.txt": "gespeichert",
                                              "t4.txt": "gespeichert"})
        self.assertEqual(sorted(self.api.calls), [f"t{n}.txt" for n in range(5)], "nothing transcribed twice")

    def test_stops_exactly_at_the_right_file(self):
        self.assert_stops_at_t2("1")

    def test_stops_at_the_same_file_with_parallel_calls(self):
        self.assert_stops_at_t2("3")

    def test_a_failed_call_counts(self):
        self.files(3)
        usage = TranscriptionUsage("claude-sonnet-5-5", 2 * 3850, 2 * 1420)        # 0.0438 USD
        self.api.scripts["t0.txt"] = [TranscriptionTruncatedError("t0.txt: abgeschnitten").with_usage(usage)]
        code, out, _ = self.intake("--budget", "0.05", "--parallel", "1")
        self.assertEqual(code, 1)
        self.assertEqual(self.api.calls, ["t0.txt"])
        self.assertIn("2 warten (Budget)", out)

    def test_estimates_of_calls_in_flight_are_reserved(self):
        """cheap calls (0.007 USD): 0.0219 reserved each; t2 waits for t0/t1 to have their real cost"""
        self.api.default = FakeTranscriber.result()                               # 1000/500 tokens: 0.007 USD
        self.files(7)
        code, out, _ = self.intake("--budget", "0.05", "--parallel", "3", "--json")
        self.assertEqual(code, 0, out)
        statuses = self.statuses(out)
        self.assertEqual([n for n, s in sorted(statuses.items()) if s == "gespeichert"],
                         ["t0.txt", "t1.txt", "t2.txt", "t3.txt", "t4.txt"])
        self.assertEqual([n for n, s in sorted(statuses.items()) if s == "wartet"], ["t5.txt", "t6.txt"])
        self.assertLessEqual(self.api.max_inside, 3)

    def test_preview_with_budget(self):
        self.files(5)
        out = self.run_ok("dokumente", "intake", str(self.outside), "--dry-run", "--budget", "0.05")
        self.assertIn("mit Budget 0,05 USD (--budget): 2 passen, 3 warten", out)
        self.assertIn("übersteigt das Budget 0,05 USD - 3 Datei(en) warten", out)
        self.assertIn("Archiv bisher: höchstens 0,00 USD", out)
        self.assertEqual(self.api.calls, [])

    def test_no_run_without_a_cap_the_default_applies_without_budget(self):
        """M1: without --budget the run has the default cap (10 USD; patched small here) - preview and run"""
        self.assertEqual(RunBudget.DEFAULT_USD, Decimal(10))
        self.files(5)
        with mock.patch.object(RunBudget, "DEFAULT_USD", Decimal("0.05")):
            out = self.run_ok("dokumente", "intake", str(self.outside), "--dry-run")
            self.assertIn("mit Budget 0,05 USD (Standard, mehr nur mit --budget USD): 2 passen, 3 warten", out)
            self.assertIn("'--budget USD' angeben", out)
            code, out, _ = self.intake("--parallel", "1", "--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out[:out.rindex("}") + 1])
        self.assertEqual((data["budget_usd"], data["budget_standard"]), ("0.05", True))
        self.assertTrue(data["budget_stopp"])
        self.assertEqual(sorted(self.api.calls), ["t0.txt", "t1.txt"])
        code, out, _ = self.intake("--budget", "1", "--json")        # an explicit --budget lifts it
        self.assertEqual(sorted(self.api.calls), [f"t{n}.txt" for n in range(5)])
        self.assertFalse(json.loads(out[:out.rindex("}") + 1])["budget_standard"])

    def test_estimate_and_budget_units(self):
        estimate = CostEstimate("claude-sonnet-5-5")
        self.assertEqual(estimate.of(2), 2 * PAGE)
        self.assertEqual(CostEstimate.pages(None, "x" * 6001, is_text=True), 3)
        self.assertEqual(CostEstimate.pages(0), 1)
        estimate.observe(PAGE / 2, 1)
        self.assertEqual(estimate.per_page, PAGE, "never cheaper than the probe")
        estimate.observe(Decimal("0.2"), 1)
        self.assertGreater(estimate.per_page, PAGE, "dearer when the run's documents are")
        budget = RunBudget(Decimal("0.05"), CostEstimate("claude-sonnet-5-5"))
        budget.reserve(1, PAGE)
        self.assertTrue(budget.fits(PAGE))
        budget.reserve(2, PAGE)
        self.assertFalse(budget.fits(PAGE))
        budget.settle(1, Decimal("0.001"), 1)
        self.assertTrue(budget.fits(PAGE))
        self.assertEqual(CostEstimate.text(Decimal("1.235")), "1,24 USD")


class ParallelTest(ParallelCase):
    def test_calls_run_in_parallel_and_only_the_main_thread_writes(self):
        barrier = threading.Barrier(3, timeout=ScriptedTranscriber.WAIT)
        for n in range(6):
            self.api.hooks[f"t{n}.txt"] = barrier.wait          # three calls must be inside at once
        writers = []
        real_add, real_rewrite = DocumentStore.add, DocumentStore.rewrite

        def add(store, *args, **kwargs):
            writers.append(threading.current_thread() is threading.main_thread())
            return real_add(store, *args, **kwargs)

        self.files(6)
        with mock.patch.object(DocumentStore, "add", autospec=True, side_effect=add):
            code, out, _ = self.intake("--parallel", "3", "--json")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.api.max_inside, 3)
        self.assertTrue(all(name.startswith("intake") for name in self.api.threads))
        self.assertEqual(writers, [True] * 6, "store writes only on the main thread")
        data = json.loads(out)
        self.assertEqual([f["quelle"][-6:] for f in data["dateien"]], [f"t{n}.txt" for n in range(6)],
                         "results in planned order")
        self.assertIs(DocumentStore.rewrite, real_rewrite)

    def test_twins_are_never_in_flight_twice(self):
        for name in ("a.txt", "b.txt", "c.txt"):
            self.put(self.outside / name, "Erfundener gleicher Brief.\n")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--parallel", "3")
        self.assertEqual(self.api.calls, ["a.txt"])
        self.assertIn("1 neu im Archiv, 2 schon im Archiv", out)
        header = self.sidecar(self.sha(b"Erfundener gleicher Brief.\n")).header
        self.assertEqual(len(header.herkunft), 3, "every place of discovery recorded")

    def test_a_twin_of_a_failed_leader_waits(self):
        for name in ("a.txt", "b.txt"):
            self.put(self.outside / name, "Erfundener gleicher Brief.\n")
        self.api.scripts["a.txt"] = [ApiCallError("a.txt: kaputt", status=400)]
        code, out, _ = self.intake("--parallel", "3")
        self.assertEqual(code, 1)
        self.assertEqual(self.api.calls, ["a.txt"])
        self.assertIn("wartet auf a.txt (gleicher Inhalt, nicht abgelegt)", out)

    def test_progress_lines_in_text_mode_only(self):
        self.files(2)
        out = self.run_ok("dokumente", "intake", str(self.outside), "--parallel", "1")
        self.assertIn("[1/2] neu t0.txt 0,02 USD (Summe 0,02 USD)", out)
        self.assertIn("[2/2] neu t1.txt 0,02 USD (Summe 0,04 USD)", out)
        self.put(self.outside / "t2.txt", "Neu.\n")
        code, out, _ = self.intake("--json")
        json.loads(out)                                   # nothing but the JSON

    def test_compact_report_above_40_files(self):
        self.api.default = FakeTranscriber.result()
        self.files(41)
        out = self.run_ok("dokumente", "intake", str(self.outside))
        self.assertIn("Gunnar, 41 Datei(en): 41 neu im Archiv.", out)
        self.assertNotIn("  neu  ", out)
        self.assertIn("(eine Zeile je Datei mit --ausfuehrlich)", out)
        self.put(self.outside / "t41.txt", "Noch einer.\n")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--ausfuehrlich")
        self.assertIn("schon da", out)


class StopTest(ParallelCase):
    def test_retryable_errors_are_retried_with_back_off(self):
        self.files(1)
        self.api.scripts["t0.txt"] = [ApiCallError("t0.txt: Ratenlimit", status=429, retryable=True),
                                      ApiCallError("t0.txt: überlastet", status=529, retryable=True),
                                      FakeTranscriber.result(**COST_ONE_PAGE)]
        out = self.run_ok("dokumente", "intake", str(self.outside))
        self.assertEqual(self.api.calls, ["t0.txt"] * 3)
        self.assertEqual(len(self.sleeps), 2)
        self.assertIn("API-Aufrufe wiederholt (Ratenlimit, Server- oder Netzfehler): 2.", out)

    def test_retries_end_and_the_file_fails(self):
        self.files(1)
        self.api.scripts["t0.txt"] = [ApiCallError("t0.txt: Serverfehler", status=503, retryable=True)]
        out, _ = self.run_fails("dokumente", "intake", str(self.outside))
        self.assertEqual(len(self.api.calls), RetryingTranscriber.RETRIES + 1)
        self.assertIn("t0.txt: Serverfehler", out)

    def test_five_api_errors_in_a_row_stop_the_run(self):
        self.files(7)
        for n in range(7):
            self.api.scripts[f"t{n}.txt"] = [ApiCallError(f"t{n}.txt: Anfrage abgelehnt (400)", status=400)]
        out, err = self.run_fails("dokumente", "intake", str(self.outside), "--parallel", "1")
        self.assertEqual(len(self.api.calls), 5)
        self.assertIn("5 API-Fehler hintereinander", err)
        self.assertIn("t6.txt: nicht versucht", out)

    def test_an_answer_ends_the_row(self):
        self.files(7)
        for n in (0, 1, 2, 3, 5, 6):
            self.api.scripts[f"t{n}.txt"] = [ApiCallError(f"t{n}.txt: Anfrage abgelehnt (400)", status=400)]
        code, out, err = self.intake("--parallel", "1")
        self.assertEqual(len(self.api.calls), 7)
        self.assertNotIn("hintereinander", err)

    def test_a_refused_key_still_stores_the_calls_in_flight(self):
        self.files(4)
        refused = threading.Event()

        def t0():
            self.api.wait_entered("t1.txt", "t2.txt")
            refused.set()
            raise ApiAuthenticationError("t0.txt: die API lehnt den Schlüssel ab (401)", status=401)

        def others():
            if not refused.wait(ScriptedTranscriber.WAIT):
                raise AssertionError("t0 never refused")

        self.api.hooks.update({"t0.txt": t0, "t1.txt": others, "t2.txt": others})
        code, out, err = self.intake("--parallel", "3", "--json")
        self.assertEqual(code, 1)
        self.assertEqual(sorted(self.api.calls), ["t0.txt", "t1.txt", "t2.txt"], "nothing sent after the refusal")
        self.assertEqual(self.statuses(out), {"t0.txt": "fehlgeschlagen", "t1.txt": "gespeichert",
                                              "t2.txt": "gespeichert", "t3.txt": "fehlgeschlagen"})
        self.assertIn("die API lehnt den Schlüssel ab (401)", json.loads(out[:out.rindex("}") + 1])["abgebrochen"])

    def test_ctrl_c_stops_sending_and_keeps_what_is_stored(self):
        self.files(3)
        self.api.scripts["t1.txt"] = [KeyboardInterrupt()]
        out, err = self.run_fails("dokumente", "intake", str(self.outside), "--parallel", "1")
        self.assertEqual(self.api.calls, ["t0.txt", "t1.txt"])
        self.assertIn("Strg+C", err)
        self.assertIn("t2.txt: nicht versucht", out)
        self.assertEqual(len(self.indexed()), 1)


class RetryingTranscriberTest(IntakeCase):
    def test_a_rate_limit_pauses_every_call(self):
        clock = [100.0]
        sleeps = []
        inner = ScriptedTranscriber()
        inner.scripts["a.txt"] = [ApiCallError("a.txt: Ratenlimit", status=429, retryable=True),
                                  FakeTranscriber.result()]
        retrying = RetryingTranscriber(inner, sleep=sleeps.append, clock=lambda: clock[0], rand=lambda: 1.0)
        for name in ("a.txt", "b.txt"):
            path = self.put(self.outside / name, "x\n")
            retrying.transcribe(TranscriptionRequest(path, "text/plain", dt.date(2026, 11, 29)))
        self.assertEqual(sleeps, [RetryingTranscriber.BASE_DELAY] * 2, "b waits for the pause a's 429 set")
        self.assertEqual(retrying.retries, 1)

    def test_back_off_grows_and_is_capped(self):
        sleeps = []
        inner = ScriptedTranscriber()
        inner.scripts["a.txt"] = [ApiCallError("a.txt: weg", retryable=True)]
        retrying = RetryingTranscriber(inner, sleep=sleeps.append, rand=lambda: 1.0)
        path = self.put(self.outside / "a.txt", "x\n")
        with self.assertRaises(ApiCallError):
            retrying.transcribe(TranscriptionRequest(path, "text/plain", dt.date(2026, 11, 29)))
        self.assertEqual(sleeps, [2.0, 4.0, 8.0, 16.0, 32.0])
        with self.assertRaises(ApiAuthenticationError):
            inner.scripts["a.txt"] = [ApiAuthenticationError("a.txt: 401", status=401)]
            retrying.transcribe(TranscriptionRequest(path, "text/plain", dt.date(2026, 11, 29)))
        self.assertEqual(len(sleeps), 5, "a refused key is never retried")
