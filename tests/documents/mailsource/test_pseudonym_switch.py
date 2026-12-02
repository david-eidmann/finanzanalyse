"""The switch [pseudonym] familiengespraeche_zur_api and the catch-up 'dokumente mailtexte --namen-nachholen':

- switch off (default): a name hit stays local exactly as before (no request);
- switch on: a name hit takes the header call - with the real ClaudeTranscriber against a fake SDK client, no
  listed name, no mail address local part leaves in the request; the sidecar holds the real text, the
  header mapped back and the note '# Pseudonymisiert'; no classification call; a hit of --ohne-inhalt and a
  held-back conversation stay local;
- catch-up: refused with the switch off; the preview counts and estimates and changes nothing; the run makes
  one header call per name-local conversation (not for a held-back one, not for one local for another
  reason), keeps nur_lokal, is resumable (a second run finds nothing) and respects --limit and --budget.
Invented names and mails only; no network."""
import json

from documents.mailsource.test_mailtexte_command import INSURER
from documents.mailsource.test_private_names_mailtexte import BARE, CERTAIN, SUBJECT, PrivateNamesCase
from documents.transcription.fake_sdk_client import FakeSdkClient, answer, message
from papierkram.core.config import Config
from papierkram.documents.intake.header_builder import HeaderBuilder
from papierkram.documents.pseudonym.pseudonymiser import Pseudonymiser
from papierkram.documents.transcription.claude_transcriber import ClaudeTranscriber

SWITCH = "[pseudonym]\npersonen = [\"Gunnar\"]\nfamiliengespraeche_zur_api = true\n"


class SwitchCase(PrivateNamesCase):
    def switch_on(self) -> None:
        self.settings_lines(SWITCH)

    def claude(self, body: dict) -> FakeSdkClient:
        """the real API transcriber (pseudonymiser from the run's settings) against a fake SDK client"""
        client = FakeSdkClient(message(body))
        config = Config.load(self.data / "settings.toml")
        self.api = ClaudeTranscriber(client, "claude-sonnet-5-5", pseudonymiser=Pseudonymiser.from_config(config))
        return client

    @staticmethod
    def header_body(**fields) -> dict:
        body = answer(**{"titel": "Vertrag: [VORNAME-1] mitversichert", "absender": "Beispiel Versicherung",
                         "zusammenfassung": "[VORNAME-1] [NACHNAME-1] ist mitversichert.", "referenzen": [],
                         "tags": [], **fields})
        del body["transkript"]
        return body


class SwitchOffTest(SwitchCase):
    def test_off_by_default_a_name_hit_stays_local(self):
        self.conversation(CERTAIN)
        data = self.texts()
        self.assertEqual(self.api.requests, [])
        self.local_doc(data)
        self.assertEqual(data["mailtexte"]["pseudonymisiert_wegen_name"], [])


class SwitchOnTest(SwitchCase):
    def setUp(self):
        super().setUp()
        self.switch_on()

    def test_a_name_hit_goes_pseudonymised_and_nothing_unmasked_leaves(self):
        client = self.claude(self.header_body())
        self.conversation(CERTAIN)
        data = self.texts()
        [params] = client.calls
        sent = json.dumps(params, ensure_ascii=False).casefold()
        for secret in ("tilda", "beispielmann", "gunnar", "service@"):
            self.assertNotIn(secret, sent, secret)
        self.assertIn("[vorname-1] [nachname-1]", sent)
        [sha] = self.stored_ids(data)
        sidecar = self.sidecar(sha)
        self.assertFalse(sidecar.header.nur_lokal)
        self.assertEqual(sidecar.header.titel, "Vertrag: Tilda mitversichert")
        self.assertEqual(sidecar.header.zusammenfassung, "Tilda Beispielmann ist mitversichert.")
        self.assertIn("Tilda Beispielmann", sidecar.text, "the real text in the archive")
        self.assertTrue(any(c.startswith(f"# {HeaderBuilder.PSEUDONYM_LABEL}:") for c in sidecar.header.kommentare))
        [entry] = data["mailtexte"]["pseudonymisiert_wegen_name"]
        self.assertEqual((entry["muster"], entry["betreff"]), ("Tilda", SUBJECT))
        self.assertEqual(data["mailtexte"]["einordnung"]["aufrufe"], 0, "no classification call")
        self.assertEqual(data["pseudonymisiert"]["aufrufe"], 1)
        self.assertGreater(data["pseudonymisiert"]["ersetzungen"], 3)

    def test_an_ambiguous_hit_needs_no_classification(self):
        self.conversation(BARE)
        self.texts()
        self.assertEqual(self.api.questions, [])
        self.assertEqual(len(self.api.requests), 1)

    def test_ohne_inhalt_stays_local_with_the_switch_on(self):
        self.conversation("Sehr geehrter Herr Beispiel,\nbetrifft Kanzlei Musterhaft, Akte 7.")
        data = self.texts("--ohne-inhalt", "Musterhaft")
        self.assertEqual(self.api.requests, [])
        self.local_doc(data)

    def test_a_held_back_conversation_stays_out(self):
        self.conversation(CERTAIN)
        self.texts("--ohne-betreff", "*Vertrag*")
        self.assertEqual((self.api.requests, self.indexed()), ([], []))

    def test_dry_run_names_the_pseudonymisation(self):
        self.conversation(CERTAIN)
        data = self.texts("--dry-run")
        self.assertTrue(any("pseudonymisiert an die API: 3 geschützte Begriffe" in n for n in data["hinweise"]),
                        data["hinweise"])


class CatchUpTest(SwitchCase):
    def archive_local(self, body: str, key: str, subject: str, d: int) -> None:
        """a conversation archived the old way: switch off, the name hit keeps it local"""
        self.received(key, subject, INSURER, d, body)
        self.reindex()

    def setUp(self):
        super().setUp()
        self.archive_local(CERTAIN, "a1@versicherung.example", "Ihr Vertrag 1", 2)
        self.archive_local(CERTAIN.replace("12,34", "56,78"), "a2@versicherung.example", "Ihr Vertrag 2", 3)
        self.archive_local(CERTAIN, "a3@versicherung.example", "Lohnabrechnung Tilda", 4)
        self.archive_local("Sehr geehrter Herr Beispiel,\nohne Namen.", "a4@versicherung.example", "Ihr Vertrag 4", 5)
        data = self.texts("--lokal")                  # the one without a name: local by Gunnar's choice
        self.assertEqual(len(self.stored_ids(data)), 3)
        data = self.texts("--nur-zurueckgehaltene", "--lokal")    # the payslip: held back, stored locally
        self.assertEqual(len(self.stored_ids(data)), 1)
        self.assertEqual(self.api.requests, [])

    def catch_up(self, *argv, code: int = 0) -> dict:
        rc, out, err = self.cli("dokumente", "mailtexte", "--namen-nachholen", *argv, "--json")
        self.assertEqual(rc, code, out + err)
        return json.loads(out)["namen_nachholen"] if out.strip().startswith("{") else {}

    def test_refused_with_the_switch_off(self):
        rc, out, err = self.cli("dokumente", "mailtexte", "--namen-nachholen", "--dry-run")
        self.assertNotEqual(rc, 0)
        self.assertIn("familiengespraeche_zur_api", out + err)
        self.assertEqual(self.api.requests, [])

    def test_preview_run_and_resume(self):
        self.switch_on()
        before = self.tree()
        preview = self.catch_up("--dry-run")
        self.assertEqual(self.tree(), before, "the preview changes nothing")
        self.assertEqual((preview["lokale_gespraeche"], preview["ohne_namen"], preview["zurueckgehalten"]), (4, 1, 1))
        self.assertEqual(len(preview["ziele"]), 2)
        self.assertGreater(float(preview["geschaetzt_usd"]), 0)
        self.assertEqual(self.api.requests, [])
        run = self.catch_up("--limit", "1")
        self.assertEqual((len(run["nachgeholt"]), run["spaeter"]), (1, 1))
        run = self.catch_up()
        self.assertEqual(len(run["nachgeholt"]), 1)
        self.assertEqual(len(self.api.requests), 2, "one header call per conversation, the held-back one never")
        self.assertTrue(all(r.header_only for r in self.api.requests))
        self.assertEqual(self.catch_up()["ziele"], [], "resumable: nothing left")
        for entry in run["nachgeholt"]:
            header = self.sidecar(entry["id"]).header
            self.assertTrue(header.nur_lokal, "nur_lokal stays")
            self.assertEqual(header.transkription.quelle, "api")

    def test_budget_stops_before_the_call(self):
        self.switch_on()
        run = self.catch_up("--budget", "0")
        self.assertEqual((run["nachgeholt"], run["budget_erreicht"], run["nicht_versucht"]), ([], True, 2))
        self.assertEqual(self.api.requests, [])
