"""mail entwurf speichern|stand|liste end to end through the CLI, with a fake Thunderbird (draft_case.py)."""
import datetime as dt
import json
import unittest

from papierkram.mail.drafts.draft_text import DraftText
from papierkram.mail.html_text import HtmlText
from papierkram.mail.attachment_info import AttachmentInfo
from papierkram.mail.drafts.compose_argument import ComposeArgument
from papierkram.mail.drafts.draft_plan import DraftPlan
from papierkram.mail.drafts.draft_saver import DraftSaver
from mail.drafts.draft_case import RECIPIENT, SENDER, DraftCase


class DraftCommandsTest(DraftCase):
    def book(self) -> dict:
        return json.loads((self.drafts_root / "buch.json").read_text(encoding="utf-8"))

    def stand(self, *args) -> dict:
        code, out, err = self.cli("mail", "entwurf", "stand", *args, "--json")
        self.assertEqual(code, 0, out + err)
        return json.loads(out)

    def test_dry_run_opens_nothing_and_writes_no_book(self):
        code, out, err = self.save("Vertrag 4711 prüfen", "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Vorschau", out)
        self.assertIn(f"Von:     {SENDER}", out)
        self.assertIn("Ordner Drafts", out)
        self.assertEqual(self.thunderbird.arguments, [])
        self.assertFalse((self.drafts_root / "buch.json").exists())
        self.assertFalse((self.drafts_root / "texte").exists())

    def test_html_text_file_makes_an_html_draft_compared_by_its_rendered_text(self):
        source = "<p>Thema:</p>\n<ul>\n  <li>erster Punkt</li>\n  <ul><li>Unterpunkt</li></ul>\n</ul>\n"
        html_file = self.tmp / "kw49.html"
        html_file.write_text(source, encoding="utf-8")
        code, out, err = self.save("KW 49", text=html_file)
        self.assertEqual(code, 0, out + err)
        argument = self.thunderbird.arguments[0]
        self.assertIn("format='1'", argument.text())
        self.assertEqual(argument.message.suffix, ".html")
        self.assertEqual(argument.message.read_text(encoding="utf-8"), source)     # Thunderbird gets the HTML
        entry = self.book()["entwuerfe"][0]
        self.assertEqual(entry["eingabe_sha256"], DraftText.sha256(HtmlText.convert(source)))

    def test_html_signature_logo_is_not_counted_as_an_attachment(self):
        logo = AttachmentInfo(0, "logo.png", "image/png", 100)
        pdf = AttachmentInfo(1, "fremd.pdf", "application/pdf", 100)
        for html, expected in ((True, [pdf]), (False, [logo, pdf])):
            with self.subTest(html=html):
                argument = ComposeArgument([RECIPIENT], SENDER, "KW 50", self.tmp / "kw50.html", html=html)
                plan = DraftPlan(nr=1, account=None, to=(RECIPIENT,), subject="KW 50", text="Thema",
                                 input_sha256="", input_file=argument.message, attachments=(), argument=argument)
                self.assertEqual(DraftSaver._own_attachments(plan, [logo, pdf]), expected)

    def test_save_enters_the_draft_with_hash_and_text_copy(self):
        attachment = self.tmp / "police, neu.pdf"
        attachment.write_bytes(b"%PDF-1.4 invented")
        code, out, err = self.save("Vertrag 4711, bitte prüfen", "--anhang", str(attachment))
        self.assertEqual(code, 0, out + err)
        self.assertIn("ich öffne jetzt kurz das Verfassen-Fenster", out)
        self.assertIn("Entwurf Nr. 1 liegt im Ordner Drafts", out)
        argument = self.thunderbird.arguments[0]
        self.assertTrue(argument.text().startswith(f"to='{RECIPIENT}',from='{SENDER}',"
                                                    "subject='Vertrag 4711, bitte prüfen',format='2',message='"))
        self.assertIn("police%2C%20neu.pdf", argument.text())
        self.assertEqual(self.thunderbird.open_windows, [])          # closed again
        entry = self.book()["entwuerfe"][0]
        self.assertEqual((entry["nr"], entry["konto"], entry["absender"], entry["an"], entry["betreff"]),
                         (1, "imap.example.de", SENDER, [RECIPIENT], "Vertrag 4711, bitte prüfen"))
        self.assertEqual(entry["anhaenge"][0]["name"], "police, neu.pdf")
        self.assertEqual(len(entry["anhaenge"][0]["sha256"]), 64)
        self.assertEqual(entry["text_sha256"], DraftText.sha256(self.text_file.read_text(encoding="utf-8")))
        self.assertEqual(entry["stand"]["zustand"], "unveraendert")
        self.assertTrue((self.drafts_root / "texte" / "0001_entwurf.txt").is_file())
        self.assertEqual((self.drafts_root / "texte" / "0001_eingabe.txt").read_text(encoding="utf-8"),
                         self.text_file.read_text(encoding="utf-8"))
        self.assertEqual(self.book()["naechste_nr"], 2)

    def test_stand_unchanged_then_edited_with_only_the_changed_sentence(self):
        self.assertEqual(self.save()[0], 0)
        self.assertEqual(self.stand()["zustand"], "unveraendert")
        edited = self.text_file.read_text(encoding="utf-8").replace("Die Police liegt bei.",
                                                                    "Die Police reiche ich nach.")
        later = dt.datetime.now() + dt.timedelta(minutes=1)
        self.profile.append(self.drafts_mbox, self.message("gunnar-edit@example.de", "Vertrag 4711 prüfen", edited,
                                                           when=later))
        result = self.stand("1")
        self.assertEqual(result["zustand"], "bearbeitet")
        self.assertEqual(result["kopien"], 1)       # the book entry's own value at save time
        self.assertEqual(result["stand"]["kopien"], 2)
        self.assertEqual(result["aenderungen"], ["- Die Police liegt bei.", "+ Die Police reiche ich nach."])
        code, out, _ = self.cli("mail", "entwurf", "stand")
        self.assertIn("von Gunnar bearbeitet", out)
        self.assertIn("2 Kopien - die jüngste zählt", out)
        self.assertNotIn("Sehr geehrte", out)        # never the whole text

    def test_new_draft_to_same_subject_is_refused_after_an_edit_unless_forced(self):
        self.assertEqual(self.save()[0], 0)
        edited = self.text_file.read_text(encoding="utf-8") + "\nPS: Bitte bis Freitag.\n"
        self.profile.append(self.drafts_mbox, self.message("gunnar-edit@example.de", "Vertrag 4711 prüfen", edited,
                                                           when=dt.datetime.now() + dt.timedelta(minutes=1)))
        code, out, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("du hast den letzten Entwurf zu diesem Betreff (Nr. 1) bearbeitet", err)
        self.assertIn("+ PS: Bitte bis Freitag.", err)
        self.assertEqual(len(self.thunderbird.arguments), 1)        # nothing opened
        code, out, err = self.save("Vertrag 4711 prüfen", "--trotzdem")
        self.assertEqual(code, 0, out + err)
        self.assertEqual([e["nr"] for e in self.book()["entwuerfe"]], [1, 2])

    def test_unchanged_last_draft_does_not_block_a_new_one_and_the_windows_do_not_mix(self):
        self.assertEqual(self.save()[0], 0)
        second = self.tmp / "brief2.txt"
        second.write_text("Sehr geehrte Damen und Herren,\n\nanbei die Unterlagen.\n", encoding="utf-8")
        code, out, err = self.save(text=second)
        self.assertEqual(code, 0, out + err)
        self.assertIn("unverändert", out)
        self.assertEqual(self.stand("1")["zustand"], "unveraendert")     # draft 2 belongs to entry 2
        self.assertEqual(self.stand("2")["zustand"], "unveraendert")

    def test_sent_with_and_without_change(self):
        self.assertEqual(self.save()[0], 0)
        body = self.text_file.read_text(encoding="utf-8")
        self.profile.write(self.drafts_mbox, b"")      # Thunderbird removes the draft after sending
        self.profile.append(self.profile.sent, self.message("sent1@example.de", "Vertrag 4711 prüfen", body,
                                                            when=dt.datetime.now() + dt.timedelta(minutes=2)))
        result = self.stand()
        self.assertEqual((result["zustand"], result["stand"]["text_abweichend"], result["aenderungen"]),
                         ("gesendet", False, []))
        self.profile.write(self.profile.sent, self.message("sent2@example.de", "Vertrag 4711 prüfen",
                                                           body.replace("bitte prüfen", "bitte rasch prüfen"),
                                                           when=dt.datetime.now() + dt.timedelta(minutes=3)))
        result = self.stand()
        self.assertEqual((result["zustand"], result["stand"]["text_abweichend"]), ("gesendet", True))
        self.assertEqual(len(result["aenderungen"]), 2)

    def test_missing_and_liste(self):
        self.assertEqual(self.save()[0], 0)
        self.profile.write(self.drafts_mbox, b"")
        self.assertEqual(self.stand()["zustand"], "nicht_gefunden")
        code, out, _ = self.cli("mail", "entwurf", "liste")
        self.assertEqual(code, 0)
        self.assertIn("nicht gefunden (Stand", out)
        listing = json.loads(self.cli("mail", "entwurf", "liste", "--json")[1])
        self.assertEqual([(r["nr"], r["zustand"]) for r in listing["entwuerfe"]], [(1, "nicht_gefunden")])
        self.assertEqual((listing["alte_entwuerfe"], listing["alte_ab_tagen"]), ([], 60))
        self.assertNotIn("Alte Entwürfe", out)

    def test_deleted_copy_does_not_count(self):
        self.assertEqual(self.save()[0], 0)
        content = self.drafts_mbox.read_bytes().replace(b"X-Mozilla-Status: 0001", b"X-Mozilla-Status: 0009")
        self.drafts_mbox.write_bytes(content)
        self.assertEqual(self.stand()["zustand"], "nicht_gefunden")

    def test_two_copies_after_save_are_counted(self):
        self.thunderbird.copies_per_save = 2
        code, out, err = self.save()
        self.assertEqual(code, 0, out + err)
        self.assertIn("2 Kopien im Ordner, die jüngste zählt", out)
        self.assertEqual(self.book()["entwuerfe"][0]["kopien"], 2)

    def test_signature_added_by_thunderbird_is_reported_and_becomes_the_reference(self):
        self.thunderbird.signature = "\n-- \nErika Muster, Beispielweg 1\n"
        code, out, err = self.save()
        self.assertEqual(code, 0, out + err)
        self.assertIn("Thunderbird hat den Text beim Speichern verändert", out)
        self.assertIn("+ -- Erika Muster, Beispielweg 1", out)
        self.assertEqual(self.stand()["zustand"], "unveraendert")

    def test_no_window_fails_without_book_entry(self):
        self.thunderbird.opens_window = False
        code, out, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("Kein Verfassen-Fenster", err)
        self.assertIn("kann ich nicht sehen", err)
        self.assertFalse((self.drafts_root / "buch.json").exists())

    def test_save_button_fails_window_stays_open(self):
        self.thunderbird.save_works = False
        code, _, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("Speichern-Knopf", err)
        self.assertIn("ist offen geblieben", err)
        self.assertEqual(self.thunderbird.open_windows, ["Vertrag 4711 prüfen"])

    def test_save_not_confirmed_leaves_window_open_and_no_entry(self):
        self.thunderbird.save_writes = False
        code, _, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("Speichern nicht bestätigt", err)
        self.assertIn("ist offen geblieben", err)
        self.assertEqual(self.thunderbird.open_windows, ["Vertrag 4711 prüfen"])
        self.assertFalse((self.drafts_root / "buch.json").exists())

    def test_window_already_open_is_refused_before_anything_starts(self):
        self.thunderbird.open_windows.append("Vertrag 4711 prüfen")
        code, _, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("ist schon offen", err)
        self.assertEqual(self.thunderbird.arguments, [])

    def test_close_failure_keeps_the_entry(self):
        self.thunderbird.close_works = False
        code, _, err = self.save()
        self.assertEqual(code, 1)
        self.assertIn("Entwurf Nr. 1 ist gespeichert und im Buch", err)
        self.assertIn("ist offen geblieben", err)
        self.assertEqual(len(self.book()["entwuerfe"]), 1)

    def test_refusals_of_bad_input(self):
        cases = [
            (("Vertrag', neu",), "Hochkomma-Komma"),
            (('Vertrag "neu"',), "Anführungszeichen"),
        ]
        for (subject,), expected in cases:
            code, _, err = self.save(subject)
            self.assertEqual(code, 1)
            self.assertIn(expected, err)
        code, _, err = self.cli("mail", "entwurf", "speichern", "--konto", "nirgends", "--an", RECIPIENT,
                                "--betreff", "x", "--text", str(self.text_file))
        self.assertIn("Konto 'nirgends' gibt es im Thunderbird-Profil nicht", err)
        latin = self.tmp / "latin.txt"
        latin.write_bytes("Grüße".encode("cp1252"))
        code, _, err = self.save(text=latin)
        self.assertIn("ist kein UTF-8", err)
        self.assertEqual(self.thunderbird.arguments, [])

    def test_stand_without_book(self):
        code, _, err = self.cli("mail", "entwurf", "stand")
        self.assertEqual(code, 1)
        self.assertIn("Noch kein Entwurf im Buch", err)
        code, out, _ = self.cli("mail", "entwurf", "liste")
        self.assertIn("Entwurfsbuch ist leer", out)


if __name__ == "__main__":
    unittest.main()
