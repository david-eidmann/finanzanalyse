"""'papierkram dokumente intake' end to end (CliCase, TranscriberFactory.create patched): the drop zone,
lokal/, explicit files, mail extracts, duplicates, Akte match, output, --limit, --dry-run."""
import datetime as dt
import json
from unittest import mock

from documents.intake.intake_case import TODAY, IntakeCase
from papierkram.documents.transcription.api_key_source import ApiKeySource
from papierkram.documents.transcription.errors import ApiKeyMissingError
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory
from support.fake_transcriber import FakeTranscriber


class DropZoneTest(IntakeCase):
    def test_drop_zone_is_stored_and_emptied(self):
        brief = self.pdf(self.zone / "Scan_0012.pdf", "Beispielwerke GmbH", "Rechnung R-0001")
        notiz = self.drop("notiz.txt", "Erfundene Notiz zum Haus.\n")
        sha_brief, sha_notiz = self.sha(brief), self.sha(notiz)
        self.api.results["Scan_0012.pdf"] = FakeTranscriber.result(
            titel="Rechnung Strom", kurzname="Beispielwerke Rechnung", tags=("Rechnung", "haus", "rechnung"))
        out = self.run_ok("dokumente", "intake")
        self.assertIn("Gunnar, 2 Datei(en): 2 neu im Archiv.", out)
        self.assertFalse(brief.exists() or notiz.exists())
        self.assertTrue(self.local_zone.is_dir(), "the intake creates both folders")
        header = self.sidecar(sha_brief).header
        self.assertEqual(header.original, "Scan_0012.pdf")
        self.assertEqual(header.tags, ("rechnung", "haus"), "display form, deduplicated by key")
        self.assertEqual(header.transkription.quelle, "api")
        self.assertFalse(header.nur_lokal)
        self.assertEqual(self.sidecar(sha_brief).model_owned_fields(), frozenset(
            ("datum", "absender", "titel", "zusammenfassung", "tags", "betrag_cent", "faellig", "frist",
             "frist_text", "handlungsbedarf", "referenzen", "text")))
        self.assertIn(f"2026/2026-11-14_beispielwerke-rechnung_{sha_brief[:8]}.pdf", self.store_files())
        self.assertEqual(self.indexed(), sorted([sha_brief, sha_notiz]))
        self.assertEqual(sorted(self.api_names()), ["Scan_0012.pdf", "notiz.txt"])
        self.assertIn("Kosten: 2000 Eingabe- und 1000 Ausgabe-Tokens, geschätzt 0.01 USD (claude-sonnet-5-5).", out)
        self.assertEqual(self.run_ok("dokumente", "reindex").count("Problem"), 0)

    def test_lokal_folder_and_flag_never_reach_the_api(self):
        secret = self.drop("Gehalt.txt", "Erfundene Gehaltsabrechnung.\n", local=True)
        loose = self.put(self.outside / "Arzt.txt", "Erfundener Arztbrief.\n")
        self.drop("offen.txt", "Erfundener offener Brief.\n")
        self.run_ok("dokumente", "intake")
        self.run_ok("dokumente", "intake", str(loose), "--lokal")
        self.assertEqual(self.api_names(), ["offen.txt"])
        self.assertEqual(sorted(r.file_name for r in self.local.requests), ["Arzt.txt", "Gehalt.txt"])
        for content in (b"Erfundene Gehaltsabrechnung.\n", b"Erfundener Arztbrief.\n"):
            header = self.sidecar(self.sha(content)).header
            self.assertTrue(header.nur_lokal)
            self.assertEqual(header.transkription.quelle, "lokal")
        self.assertFalse(secret.exists())
        self.assertTrue(loose.exists(), "an explicit file is copied")

    def test_lokal_source_refused_when_the_local_route_is_not_local(self):
        self.local = FakeTranscriber(source="api")          # a broken factory: must not be used
        secret = self.drop("Gehalt.txt", "Erfundene Gehaltsabrechnung.\n", local=True)
        out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("darf nicht an die API", out)
        self.assertEqual(self.local.requests, [])
        self.assertTrue(secret.exists())

    def test_sub_folders_are_named_not_read(self):
        self.drop("alt/brief.txt", "x")
        self.drop("temp_kopie.txt", "halb")
        self.drop(".versteckt", "x")
        out = self.run_ok("dokumente", "intake")
        self.assertIn("inbox/dokumente/alt/: Unterordner werden nicht gelesen", out)
        self.assertIn("ist leer", out)
        self.assertEqual(self.api.requests, [])

    def test_explicit_paths(self):
        copy = self.put(self.outside / "a.txt", "Erfundenes A.\n")
        moved = self.drop("b.txt", "Erfundenes B.\n")
        self.run_ok("dokumente", "intake", str(copy), str(moved), "--akte", "haus/beispiel", "--tag", "Wichtig")
        self.assertTrue(copy.exists())
        self.assertFalse(moved.exists(), "a file in the drop zone is moved even when named")
        header = self.sidecar(self.sha(copy)).header
        self.assertEqual(header.akten, ("haus/beispiel",))
        self.assertEqual(header.tags, ("rechnung", "wichtig"))
        self.assertNotIn("tags", self.sidecar(self.sha(copy)).model_owned_fields(), "a preset counts as hand-set")
        self.assertIn("Datei nicht gefunden", self.run_fails("dokumente", "intake", str(self.outside / "fehlt.pdf"))[0])

    def test_mail_extract_is_moved_with_its_json(self):
        folder = self.data / "inbox" / "mail" / "42"
        pdf = self.pdf(folder / "Beitragsrechnung_2026.pdf", "Erfundene Beitragsrechnung")
        (folder / "Beitragsrechnung_2026.pdf.json").write_text(json.dumps({
            "date": "2026-11-20T10:00:00", "subject": "Ihre Beitragsrechnung",
            "original_name": "Beitragsrechnung_2026.pdf", "sha256": self.sha(pdf)}), encoding="utf-8")
        self.run_ok("dokumente", "intake", str(pdf))
        self.assertFalse(folder.exists(), "file, JSON and the empty folder are gone")
        hints = self.api.requests[0].hints
        self.assertEqual((hints.date, hints.title), (dt.date(2026, 11, 20), "Beitragsrechnung 2026"))
        self.assertIn("Ihre Beitragsrechnung", hints.note)


class DuplicateTest(IntakeCase):
    def test_duplicate_merges_presets_and_empties_the_inbox(self):
        first = self.put(self.outside / "a.txt", "Erfundener Brief.\n")
        self.run_ok("dokumente", "intake", str(first))
        sha = self.sha(first)
        before = len(self.api.requests)
        again = self.drop("nochmal.txt", "Erfundener Brief.\n")
        out = self.run_ok("dokumente", "intake", "--akte", "haus/beispiel", "--tag", "wichtig")
        self.assertIn("1 schon im Archiv", out)
        self.assertIn("ergänzt: haus/beispiel, wichtig", out)
        self.assertEqual(len(self.api.requests), before, "no second transcription")
        self.assertFalse(again.exists())
        header = self.sidecar(sha).header
        self.assertEqual((header.akten, header.tags), (("haus/beispiel",), ("rechnung", "wichtig")))
        self.assertEqual(len(self.store_files()), 2)

    def test_same_content_twice_in_one_run(self):
        self.drop("a.txt", "Gleich.\n")
        self.drop("b.txt", "Gleich.\n")
        out = self.run_ok("dokumente", "intake")
        self.assertIn("1 neu im Archiv, 1 schon im Archiv", out)
        self.assertEqual(len(self.store_files()), 2)
        self.assertEqual(list(self.zone.glob("*.txt")), [])


class AkteMatchTest(IntakeCase):
    def test_contract_number_adds_the_akte(self):
        self.akte("versicherung/beispiel_kfz", "VS-123/456 78")
        self.akte("haus/kurz", "1234")      # too short to match
        self.api.default = FakeTranscriber.result(referenzen=(("Versicherungsschein", "vs 12345678"),
                                                              ("Kundennummer", "1234")))
        out = self.run_ok("dokumente", "intake", str(self.put(self.outside / "p.txt", "Police.\n")))
        self.assertEqual(self.sidecar(self.sha(b"Police.\n")).header.akten, ("versicherung/beispiel_kfz",))
        self.assertIn("Akte erkannt: versicherung/beispiel_kfz (über Versicherungsschein vs 12345678)", out)


class ReportTest(IntakeCase):
    def test_what_to_do_by_when_and_json(self):
        soon = TODAY + dt.timedelta(days=10)
        self.api.default = FakeTranscriber.result(
            titel="Beitragsrechnung", frist=soon, frist_text="Widerspruch möglich", handlungsbedarf="Beitrag prüfen",
            faellig=TODAY + dt.timedelta(days=1), betrag_cent=12345)
        self.drop("r.txt", "Erfundene Rechnung.\n")
        out = self.run_ok("dokumente", "intake")
        lines = out.splitlines()
        todo = lines.index("Zu tun (abhaken mit 'papierkram dokumente tag add <id> erledigt', Zahlung: bezahlt):")
        # measured on the intake day, nothing can be overdue: a date before eingang is not open
        self.assertIn(f"{TODAY + dt.timedelta(days=1):%d.%m.%Y}  fällig", lines[todo + 1])
        self.assertIn("zahlen: 123,45", lines[todo + 1])
        self.assertIn(f"{soon:%d.%m.%Y}  Frist", lines[todo + 2])
        self.assertIn("Widerspruch möglich - Beitrag prüfen", lines[todo + 2])
        self.assertTrue(lines[todo + 3].startswith("Kosten:"))

        self.drop("s.txt", "Zweite Rechnung.\n")
        self.drop("kaputt.rtf", "x")
        code, out, _ = self.cli("dokumente", "intake", "--json")
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(set(data), {"probelauf", "anzahl", "dateien", "zu_tun", "kosten", "hinweise", "fehlgeschlagen",
                                     "abgebrochen", "budget_usd", "budget_standard", "budget_stopp",
                                     "geschaetzt_usd", "archiv_bisher_usd", "archiv_bisher_gescheitert_usd",
                                     "wiederholungen", "fassungen",
                                     "vorschau", "wuerde_scheitern", "ohne_textschicht", "aus_gemischtem_bankordner",
                                     "freigegebene_bankunterlagen", "ohne_abschrift", "nur_lokal_wegen_name",
                                     "beipack_ausgelassen", "pseudonymisiert", "pseudonym_hinweise",
                                     "nicht_aufgenommen"})
        self.assertEqual(data["anzahl"], {"fehlgeschlagen": 1, "gespeichert": 1})
        failed = next(f for f in data["dateien"] if f["status"] == "fehlgeschlagen")
        self.assertIn("kaputt.rtf: RTF-Dokument ('.rtf') wird nicht gelesen - in Word oder LibreOffice", failed["grund"])
        self.assertEqual(data["kosten"]["input_tokens"], 1000)
        self.assertEqual(len(data["zu_tun"]), 2)


class LimitAndDryRunTest(IntakeCase):
    def test_limit(self):
        for n in range(3):
            self.drop(f"{n}.txt", f"Brief {n}.\n")
        out = self.run_ok("dokumente", "intake", "--limit", "1")
        self.assertIn("1 neu im Archiv, 2 warten (--limit)", out)
        self.assertEqual(len(self.api.requests), 1)
        self.assertEqual(sorted(p.name for p in self.zone.glob("*.txt")), ["1.txt", "2.txt"])

    def test_dry_run_stores_nothing_calls_nothing_and_refreshes_only_the_list(self):
        self.pdf(self.zone / "brief.pdf", "Erfundener Brief")
        self.drop("tabelle.rtf", "x")
        self.drop("geheim.txt", "Geheim.\n", local=True)
        known = self.put(self.outside / "k.txt", "Bekannt.\n")
        self.run_ok("dokumente", "intake", str(known))
        self.drop("k.txt", "Bekannt.\n")
        before, rows = self.tree(), self.indexed()
        self.create_calls.clear()
        no_key = ApiKeySource(self.tmp / "keine.env", environ={})
        with mock.patch.object(TranscriberFactory, "key_source", return_value=no_key):
            out, _ = self.run_fails("dokumente", "intake", "--dry-run")     # files would fail: exit 1
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.indexed(), rows)
        self.assertEqual(self.create_calls, [], "no transcriber, no API call")
        self.assertIn("Probelauf ohne API und ohne Ablage: 4 Datei(en)", out)
        # the list: only the certain failure (type), not 'key missing'; the preview says it refreshed it
        self.assertEqual(self.rows("SELECT name, reason, tries FROM document_not_filed"), [("tabelle.rtf", "dateityp", 0)])
        self.assertTrue(out.rstrip().endswith("zeigen mit 'papierkram dokumente nicht-aufgenommen'."), out)
        self.assertIn("Nicht aufgenommen (nur diese Liste aufgefrischt): 1 gescheitert, 0 ausgelassen", out)
        self.assertIn("inbox/dokumente/brief.pdf (pdf, 1 kB, 1 S., api) - würde scheitern: Gunnar, der Schlüssel", out)
        self.assertIn("tabelle.rtf", out)
        self.assertIn("wird nicht gelesen - in Word oder LibreOffice als .docx oder PDF speichern", out)
        self.assertIn("inbox/dokumente/lokal/geheim.txt (txt, 1 kB, lokal) - würde gespeichert", out)
        self.assertIn("schon da", out)

    def test_dry_run_never_shows_the_key(self):
        self.drop("brief.txt", "Brief.\n")
        sentinel = "sk-erfunden-0123456789abcdef"
        source = ApiKeySource(self.tmp / "keine.env", environ={ApiKeySource.VARIABLE: sentinel})
        with mock.patch.object(TranscriberFactory, "key_source", return_value=source) as key_source:
            code, out, err = self.cli("dokumente", "intake", "--dry-run", "--json")
        self.assertTrue(key_source.called, "the preview asked for the key (the sentinel was there to leak)")
        self.assertEqual(code, 0, err)
        self.assertNotIn(sentinel, out + err)
        self.assertNotIn(sentinel, (self.data / "papierkram.log").read_text(encoding="utf-8"))
        self.assertIsNone(json.loads(out)["dateien"][0]["grund"])

    def test_missing_key_aborts_before_the_first_file(self):
        self.api = None
        a = self.drop("a.txt", "A.\n")
        b = self.drop("b.txt", "B.\n", local=True)

        def create(ctx, model, local):
            if local:
                return self.local
            raise ApiKeyMissingError("Gunnar, der Schlüssel für die Claude-API fehlt")

        with mock.patch.object(TranscriberFactory, "create", side_effect=create):
            code, out, err = self.cli("dokumente", "intake")
        self.assertEqual(code, 1)
        self.assertIn("Schlüssel für die Claude-API fehlt", err)
        self.assertTrue(a.exists() and b.exists())
        self.assertEqual(self.local.requests, [], "not even the local file was taken")
        self.assertEqual(self.store_files(), [])

    def test_model_is_checked_and_passed(self):
        self.drop("a.txt", "A.\n")
        self.assertIn("nicht vorgesehen", self.run_fails("dokumente", "intake", "--modell", "gpt-x")[1])
        self.run_ok("dokumente", "intake", "--modell", "claude-opus-5-5")
        self.assertIn(("claude-opus-5-5", False), self.create_calls)


if __name__ == "__main__":
    import unittest
    unittest.main()
