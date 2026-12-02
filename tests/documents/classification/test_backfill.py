"""'dokumente einstufen' and 'dokumente einstufung' end to end through the CLI in a temporary data dir: a small
invented archive, a real ClaudeTranscriber on a fake SDK client (TranscriberFactory.create patched - no network,
no key), dry run, run, resume, hand-set values, local documents, budget, limit, failures, reindex."""
import json
from unittest import mock

from documents.archive.archive_case import ArchiveCase, info
from documents.transcription.fake_sdk_client import FakeSdkClient, message
from papierkram.core.data_dir import DataDir
from papierkram.documents.archive.sidecar import Sidecar
from papierkram.documents.classification.classification_rules import ClassificationRules
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory

MODEL = "claude-haiku-5-5"
TAX = {"wichtigkeit": 8, "kategorie": "steuer/lohnsteuer"}
HOME = {"wichtigkeit": 9, "kategorie": "wohnen/miete"}
RULES = ClassificationRules.from_file(DataDir.repo_root() / "regeln" / ClassificationRules.FILE_NAME)


class BackfillCase(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.a = self.put(b"doc a", "bescheid-a", "Lohnsteuerbescheinigung 2026 mit Text.", "a.pdf",
                          titel="Lohnsteuerbescheinigung", absender="Beispiel AG", tags=("steuer",))
        self.b = self.put(b"doc b", "bescheid-b", "Noch eine Bescheinigung.", "b.pdf", titel="Bescheinigung",
                          absender="Beispiel AG")
        self.local = self.put(b"doc l", "privat-l", "Nur lokal gelesen.", "l.pdf", titel="Privater Brief",
                              absender="Tante Beispiel", nur_lokal=True, transkription=info(quelle="lokal", modell=""))
        self.index().refresh()
        self.client = FakeSdkClient(message(TAX, model=MODEL))
        self.create = mock.patch.object(TranscriberFactory, "create", return_value=ClaudeTranscriber(
            self.client, MODEL, pseudonymiser=Pseudonymiser()))
        self.factory = self.create.start()
        self.addCleanup(self.create.stop)

    def run_einstufen(self, *argv, code=0):
        got, out, err = self.cli("dokumente", "einstufen", *argv)
        self.assertEqual(got, code, out + err)
        return out

    def docs(self) -> dict:
        return {d.original_name: d for d in self.repo.all()}

    def sidecar(self, name: str) -> Sidecar:
        return self.store.open(self.docs()[name].path).sidecar

    def sidecar_bytes(self) -> dict:
        return {p.name: p.read_bytes() for p in sorted((self.data / "dokumente").rglob("*.md"))}

    def assert_classified(self, name: str, value: dict):
        header = self.sidecar(name).header
        main, _, sub = value["kategorie"].partition("/")
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie),
                         (value["wichtigkeit"], main, sub))
        doc = self.docs()[name]
        self.assertEqual((doc.importance, doc.category, doc.subcategory), (value["wichtigkeit"], main, sub))
        return header


class DryRunTest(BackfillCase):
    def test_dry_run_sends_and_writes_nothing(self):
        before = self.sidecar_bytes()
        out = self.run_einstufen("--dry-run")
        self.assertEqual(self.client.calls, [])
        self.factory.assert_not_called()
        self.assertEqual(self.sidecar_bytes(), before)
        self.assertIn("Vorschau", out)
        self.assertIn("mit Aufruf: 2", out)
        self.assertIn("ohne Aufruf geschätzt (Tabelle in regeln/einstufung.toml): 1", out)
        self.assertTrue(all(d.importance is None for d in self.repo.all()))

    def test_dry_run_json(self):
        data = json.loads(self.run_einstufen("--dry-run", "--json"))["einstufen"]
        self.assertTrue(data["vorschau"])
        self.assertEqual((data["dokumente"], data["mit_aufruf"], data["ohne_aufruf"]), (3, 2, 1))
        self.assertEqual(data["eingestuft"], [])


class RunTest(BackfillCase):
    def test_run_writes_sidecars_and_index(self):
        out = self.run_einstufen()
        self.assertEqual(len(self.client.calls), 2, "one call per document that may see the API")
        for name in ("a.pdf", "b.pdf"):
            header = self.assert_classified(name, TAX)
            self.assertEqual(header.einstufung.quelle, "api")
            self.assertEqual(header.einstufung.modell, MODEL)
            self.assertGreater(header.einstufung.kosten_usd, 0)
            self.assertEqual(set(header.einstufung.stand), {"wichtigkeit", "kategorie", "unterkategorie"})
            self.assertEqual(header.classification_by_hand(), frozenset())
            self.assertEqual(self.docs()[name].classification_source, "api")
        self.assertIn("eingestuft: 2, geschätzt: 1, gescheitert: 0", out)

    def test_calls_carry_no_file_and_one_document_each(self):
        self.run_einstufen()
        for params in self.client.calls:
            self.assertEqual(params["model"], MODEL)
            [block] = params["messages"][0]["content"]
            self.assertEqual(block["type"], "text")
            self.assertIn("Beispiel AG", block["text"])
        sent = " ".join(p["messages"][0]["content"][0]["text"] for p in self.client.calls)
        self.assertIn("Lohnsteuerbescheinigung 2026 mit Text.", sent)
        self.assertNotIn("Nur lokal gelesen", sent)
        self.assertNotIn("Tante Beispiel", sent)

    def test_local_document_is_estimated_without_a_call(self):
        self.run_einstufen()
        header = self.sidecar("l.pdf").header
        expected = RULES.estimate(header.tags, header.absender, header.titel)
        self.assertEqual((header.wichtigkeit, header.kategorie, header.unterkategorie),
                         (expected.wichtigkeit, expected.kategorie, expected.unterkategorie))
        self.assertEqual(header.einstufung.quelle, "geschaetzt")
        self.assertEqual(header.einstufung.modell, "")
        self.assertIsNone(header.einstufung.kosten_usd)
        self.assertEqual(self.docs()["l.pdf"].classification_source, "geschaetzt")
        self.assertEqual(len(self.client.calls), 2)

    def test_second_run_skips_everything(self):
        self.run_einstufen()
        before = self.sidecar_bytes()
        out = self.run_einstufen()
        self.assertEqual(len(self.client.calls), 2, "no new call")
        self.assertEqual(self.sidecar_bytes(), before)
        self.assertIn("mit Aufruf: 0", out)
        self.assertIn("schon eingestuft (übersprungen): 3", out)

    def test_nochmal_asks_again_but_keeps_hand_values(self):
        self.run_einstufen()
        ref = self.docs()["a.pdf"].sha256[:8]
        code, out, err = self.cli("dokumente", "einstufung", ref, "--wichtigkeit", "3")
        self.assertEqual(code, 0, err)
        self.assertIn("jetzt", out)
        self.assertEqual(self.docs()["a.pdf"].classification_hand, ("wichtigkeit",))
        self.client.messages.outcome = message(HOME, model=MODEL)
        self.run_einstufen("--nochmal")
        self.assertEqual(len(self.client.calls), 4)
        a = self.sidecar("a.pdf").header
        self.assertEqual((a.wichtigkeit, a.kategorie, a.unterkategorie), (3, "wohnen", "miete"))
        self.assertEqual(a.classification_by_hand(), {"wichtigkeit"})
        self.assertEqual(self.docs()["a.pdf"].importance, 3)
        self.assert_classified("b.pdf", HOME)

    def test_hand_category_keeps_both_category_fields(self):
        ref = self.docs()["a.pdf"].sha256[:8]
        self.assertEqual(self.cli("dokumente", "einstufung", ref, "--kategorie", "wohnen")[0], 0)
        self.run_einstufen()
        a = self.sidecar("a.pdf").header
        self.assertEqual((a.wichtigkeit, a.kategorie, a.unterkategorie), (8, "wohnen", "sonstiges"))
        self.assertEqual(a.classification_by_hand(), {"kategorie", "unterkategorie"})

    def test_cleared_field_is_filled_again(self):
        self.run_einstufen()
        ref = self.docs()["a.pdf"].sha256[:8]
        self.assertEqual(self.cli("dokumente", "einstufung", ref, "--wichtigkeit", "3")[0], 0)
        self.assertEqual(self.cli("dokumente", "einstufung", ref, "--weg", "wichtigkeit")[0], 0)
        self.assertIsNone(self.docs()["a.pdf"].importance)
        self.run_einstufen()
        self.assertEqual(len(self.client.calls), 3, "only the document with an open field is asked")
        self.assert_classified("a.pdf", TAX)

    def test_reindex_reproduces_the_index_columns(self):
        self.run_einstufen()
        self.cli("dokumente", "einstufung", self.docs()["b.pdf"].sha256[:8], "--wichtigkeit", "2")
        columns = lambda: [(d.sha256, d.importance, d.category, d.subcategory, d.classification_source,
                            d.classification_hand) for d in sorted(self.repo.all(), key=lambda d: d.sha256)]
        before, dump = columns(), self.table_dump()
        code, out, err = self.cli("dokumente", "reindex")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(columns(), before)
        self.assertEqual(self.table_dump(), dump)
        self.assertTrue(any(row[5] == ("wichtigkeit",) for row in before))


class LimitsTest(BackfillCase):
    def test_budget_zero_makes_no_call(self):
        out = self.run_einstufen("--budget", "0")
        self.assertEqual(self.client.calls, [])
        self.assertIn("Budget", out)
        self.assertIsNone(self.docs()["a.pdf"].importance)
        self.assertEqual(self.docs()["l.pdf"].classification_source, "geschaetzt", "the free estimate is still done")

    def test_limit_takes_the_newest_documents_with_a_call(self):
        out = self.run_einstufen("--limit", "1")
        self.assertEqual(len(self.client.calls), 1)
        self.assertIn("1 weitere wegen --limit später", out)
        self.assertEqual(sum(d.importance is not None for d in self.repo.all()), 2, "one call + the estimate")

    def test_wrong_options_are_refused(self):
        self.assertNotEqual(self.cli("dokumente", "einstufen", "--parallel", "99")[0], 0)
        self.assertEqual(self.client.calls, [])


class FailureTest(BackfillCase):
    def test_answer_outside_the_catalogue_stores_nothing(self):
        self.client.messages.outcome = message({"wichtigkeit": 8, "kategorie": "steuer/gibtsnicht"}, model=MODEL)
        before = self.sidecar_bytes()
        out = self.run_einstufen(code=1)
        self.assertIn("gescheitert: 2", out)
        for name in ("a.pdf", "b.pdf"):
            self.assertIsNone(self.docs()[name].importance)
        after = self.sidecar_bytes()
        for name in ("a.pdf", "b.pdf"):
            key = self.store.open(self.docs()[name].path).sidecar_path.name
            self.assertEqual(after[key], before[key], name)

    def test_importance_out_of_range_stores_nothing(self):
        self.client.messages.outcome = message({"wichtigkeit": 11, "kategorie": "steuer/lohnsteuer"}, model=MODEL)
        self.run_einstufen(code=1)
        self.assertIsNone(self.docs()["a.pdf"].importance)
