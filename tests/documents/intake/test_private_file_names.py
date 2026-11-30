"""Gunnar's private name list on file names: a source whose file name holds a listed name goes the local
path in the same run (drop zone, folder, mail attachment) - nothing sent, no classification call; the same
file under a neutral name goes to the API; a name inside a longer word does not hit. Invented names only."""
import json

from documents.mailsource.mails_case import MailsCase


class PrivateFileNameCase(MailsCase):
    def setUp(self):
        super().setUp()
        settings = self.data / "settings.toml"
        settings.write_bytes(settings.read_bytes() + b'\n[privat]\nnur_lokal = ["Tilda"]\nfamilienname = "Beispielmann"\n')

    def intake_json(self, *argv) -> dict:
        code, out, err = self.finanz("dokumente", "intake", *argv, "--json")
        self.assertEqual(code, 0, out + err)
        return json.loads(out)

    def stored_local(self, data: dict) -> dict[str, bool]:
        """file name -> nur_lokal of its stored document"""
        out = {}
        for f in data["dateien"]:
            if f["status"] == "gespeichert":
                out[f["quelle"].replace("\\", "/").rsplit("/", 1)[-1]] = self.sidecar(f["id"]).header.nur_lokal
        return out


class IntakeFileNameTest(PrivateFileNameCase):
    def test_drop_zone_and_folder(self):
        self.pdf(self.zone / "Zeugnis_Tilda_2024.pdf", "Erfundenes Zeugnis")
        self.pdf(self.zone / "Rechnung_Atomstrom.pdf", "Erfundene Rechnung")
        self.pdf(self.outside / "tilda-impfpass.pdf", "Erfundener Impfpass")
        self.pdf(self.outside / "Mathilda_Rechnung.pdf", "Erfundene Rechnung zwei")
        data = self.intake_json()
        data_folder = self.intake_json(str(self.outside))
        self.assertEqual(sorted(self.api_names()), ["Mathilda_Rechnung.pdf", "Rechnung_Atomstrom.pdf"])
        self.assertEqual(self.api.questions, [], "a file name needs no classification")
        self.assertEqual(self.stored_local(data), {"Zeugnis_Tilda_2024.pdf": True, "Rechnung_Atomstrom.pdf": False})
        self.assertEqual(self.stored_local(data_folder), {"tilda-impfpass.pdf": True, "Mathilda_Rechnung.pdf": False})
        [entry] = data["nur_lokal_wegen_name"]
        self.assertEqual(entry["muster"], "Tilda")
        self.assertIn("Zeugnis_Tilda_2024.pdf", entry["quelle"])

    def test_same_content_neutral_name_goes_to_the_api(self):
        self.pdf(self.zone / "Tilda.pdf", "Erfundenes Schreiben A")
        self.intake_json()
        self.pdf(self.zone / "Schreiben.pdf", "Erfundenes Schreiben B")
        self.intake_json()
        self.assertEqual(self.api_names(), ["Schreiben.pdf"])


class MailAttachmentFileNameTest(PrivateFileNameCase):
    def test_attachment_named_after_a_listed_name_stays_local(self):
        self.index(self.mail("m1@schule.example", "Ihre Rechnung Schulgeld", "Schule <buero@schule-beispiel.example>",
                             [self.attachment("Zeugnis_Tilda.pdf", self.pdf_bytes("z.pdf")),
                              self.attachment("Rechnung_Schulgeld.pdf", self.pdf_bytes("r.pdf"))]))
        data = self.mails_json()
        self.assertEqual(self.api_names(), ["Rechnung_Schulgeld.pdf"])
        self.assertEqual(self.api.questions, [])
        self.assertEqual(self.stored_local(data), {"Zeugnis_Tilda.pdf": True, "Rechnung_Schulgeld.pdf": False})
        self.assert_no_staging()
