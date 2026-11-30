"""Money: every failure after a paid API call is remembered for the file's content with its cost
(document_paid_failure), the next run sends nothing for it (preview 'schon bezahlt und gescheitert'),
--nochmal sends it again on purpose, a store failure after a good paid answer counts as well, and the
archive cost includes what was paid for nothing. Invented data only."""
import json
import sqlite3
from decimal import Decimal
from unittest import mock

from documents.intake.intake_case import IntakeCase
from finanzanalyse.documents.archive.archive_store_error import ArchiveStoreError
from finanzanalyse.documents.archive.document_store import DocumentStore
from finanzanalyse.documents.notfiled.paid_failures import PaidFailures
from finanzanalyse.documents.transcription.errors import (InvalidTranscriptionResponseError,
                                                          TranscriptionIncompleteError, TranscriptionRefusedError,
                                                          TranscriptionTruncatedError)
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage

USAGE = TranscriptionUsage("claude-sonnet-5-5", 30000, 2000)


class PaidFailureTest(IntakeCase):
    def paid(self) -> dict:
        return {r[0]: r[1:] for r in self.rows("SELECT sha256, reason, calls, cost_usd FROM document_paid_failure")}

    def test_each_paid_failure_is_remembered_and_not_sent_again(self):
        errors = {"abgelehnt.txt": (TranscriptionRefusedError("abgelehnt.txt: abgelehnt"), "abgelehnt"),
                  "lang.txt": (TranscriptionTruncatedError("lang.txt: abgeschnitten", max_tokens=64000),
                               "abgeschnitten"),
                  "kaputt.txt": (InvalidTranscriptionResponseError("kaputt.txt: kein JSON"), "antwort_unlesbar"),
                  "luecke.txt": (TranscriptionIncompleteError("luecke.txt: Seite 2 fehlt"), "unvollstaendig")}
        shas = {}
        for name, (error, _) in errors.items():
            self.api.results[name] = error.with_usage(USAGE)
            shas[name] = self.sha(self.drop(name, f"Erfundener Brief {name}.\n"))
        self.run_fails("dokumente", "intake")
        self.assertEqual(sorted(self.api_names()), sorted(errors))
        paid = self.paid()
        for name, (_, reason) in errors.items():
            self.assertEqual(paid[shas[name]], (reason, 1, str(USAGE.cost())), name)

        out, _ = self.run_fails("dokumente", "intake")
        self.assertEqual(len(self.api.requests), len(errors), "the second run sends nothing")
        self.assertEqual(out.count("schon einmal an die API geschickt und bezahlt"), len(errors))
        code, out, _ = self.finanz("dokumente", "intake", "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(data["vorschau"]["schon bezahlt und gescheitert"], len(errors))
        self.assertEqual(data["wuerde_scheitern"], len(errors))
        self.assertTrue(all(f["bezahlt_gescheitert"] for f in data["dateien"]))
        self.assertEqual(Decimal(data["archiv_bisher_gescheitert_usd"]), (USAGE.cost() * 4).quantize(Decimal("0.0001")))
        self.assertEqual(Decimal(data["archiv_bisher_usd"]), Decimal(data["archiv_bisher_gescheitert_usd"]))

    def test_nochmal_sends_again_and_sums_the_cost(self):
        self.api.results["a.txt"] = TranscriptionRefusedError("a.txt: abgelehnt").with_usage(USAGE)
        sha = self.sha(self.drop("a.txt", "Erfundener Brief.\n"))
        self.run_fails("dokumente", "intake")
        self.run_fails("dokumente", "intake", "--nochmal")
        self.assertEqual(self.api_names(), ["a.txt", "a.txt"])
        self.assertEqual(self.paid()[sha], ("abgelehnt", 2, str(USAGE.cost() * 2)))
        del self.api.results["a.txt"]
        self.run_ok("dokumente", "intake", "--nochmal")
        self.assertEqual(self.indexed(), [sha])
        self.assertEqual(self.paid()[sha][1], 2, "the money spent stays remembered")

    def test_a_store_failure_after_a_paid_answer_is_remembered(self):
        sha = self.sha(self.drop("rechnung.txt", "Erfundene Rechnung.\n"))
        with mock.patch.object(DocumentStore, "add", side_effect=ArchiveStoreError("Platte voll (erfunden)")):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("Platte voll", out)
        reason, calls, cost = self.paid()[sha]
        self.assertEqual((reason, calls), ("ablage", 1))
        self.assertGreater(Decimal(cost), 0)
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), ["rechnung.txt"], "not paid twice")

    def test_a_failure_to_remember_is_named_with_the_file(self):
        self.api.results["a.txt"] = TranscriptionRefusedError("a.txt: abgelehnt").with_usage(USAGE)
        self.drop("a.txt", "Erfundener Brief.\n")
        with mock.patch.object(PaidFailures, "record", side_effect=sqlite3.OperationalError("database is locked")):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("a.txt: abgelehnt", out)
        self.assertIn("ACHTUNG: die Kosten dieses Aufrufs sind nicht vermerkt", out)


if __name__ == "__main__":
    import unittest
    unittest.main()
