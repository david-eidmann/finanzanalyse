"""ComposeArgument: the -compose string, checked against a copy of Thunderbird's GetArgs (thunderbird_get_args.py)."""
import unittest
from pathlib import Path

from papierkram.mail.drafts.compose_argument import ComposeArgument
from papierkram.mail.drafts.draft_error import DraftError
from mail.drafts.thunderbird_get_args import ThunderbirdGetArgs

SENDER = "erika.muster@example.de"
TO = "service@versicherung-beispiel.example"
TEXT = Path(r"C:\Beispiel\mail_entwuerfe\texte\0001_eingabe.txt")


class ComposeArgumentTest(unittest.TestCase):
    def build(self, subject="Vertrag 4711", to=(TO,), attachments=(), sender=SENDER, message=TEXT):
        return ComposeArgument(list(to), sender, subject, message, list(attachments))

    def test_format_has_every_value_in_single_quotes(self):
        self.assertEqual(self.build().text(),
                         f"to='{TO}',from='{SENDER}',subject='Vertrag 4711',format='2',message='{TEXT}'")

    def test_html_draft_asks_for_the_html_format(self):
        argument = ComposeArgument([TO], SENDER, "KW 49", TEXT.with_suffix(".html"), html=True)
        self.assertEqual(ThunderbirdGetArgs.parse(argument.text())["format"], "1")

    def test_values_come_back_unchanged_through_get_args(self):
        subjects = ["Vertrag 4711, bitte prüfen", "Rock 'n' Roll", "Zitat am Ende'", "'Zitat am Anfang",
                    "a=b, c='d", "Anfrage zu Ihrem Schreiben vom 1.12. (Nr. 0815)", "Ä Ö Ü ß € – „Text“",
                    "-beginnt mit Strich", "100 % sicher?"]
        for subject in subjects:
            with self.subTest(subject=subject):
                argument = self.build(subject, to=(TO, "zweite@example.de"))
                args = ThunderbirdGetArgs.parse(argument.text())
                self.assertEqual(args, {"to": f"{TO}, zweite@example.de", "from": SENDER, "subject": subject,
                                        "format": "2", "message": str(TEXT)})

    def test_attachment_uris_encode_comma_and_quote_and_survive_get_args(self):
        first = Path(r"C:\Beispiel\police, neu.pdf")
        second = Path(r"C:\Beispiel\O'Brien Vertrag.pdf")
        argument = self.build(attachments=(first, second))
        args = ThunderbirdGetArgs.parse(argument.text())
        self.assertEqual(args["attachment"],
                         "file:///C:/Beispiel/police%2C%20neu.pdf,file:///C:/Beispiel/O%27Brien%20Vertrag.pdf")
        self.assertNotIn("',", args["attachment"])

    def test_quote_comma_would_cut_the_value_and_is_refused(self):
        broken = ThunderbirdGetArgs.parse("subject='Vertrag', neu',format='2'")
        self.assertNotEqual(broken.get("subject"), "Vertrag', neu")      # why it is refused
        with self.assertRaisesRegex(DraftError, "Hochkomma-Komma"):
            self.build("Vertrag', neu")

    def test_refusals(self):
        cases = [
            (dict(subject='Vertrag "neu"'), "Anführungszeichen"),
            (dict(subject="Zeile\nzwei"), "Steuerzeichen 0x0a"),
            (dict(subject="Feld\x01Trenner"), "Steuerzeichen 0x01"),
            (dict(subject=""), "Betreff ist leer"),
            (dict(subject=" Vertrag"), "Leerraum"),
            (dict(to=()), "Kein Empfänger"),
            (dict(to=("Erika <erika@example.de>",)), "keine einfache Mailadresse"),
            (dict(to=("a@example.de,b@example.de",)), "keine einfache Mailadresse"),
            (dict(sender="keine-adresse"), "keine einfache Mailadresse"),
            (dict(message=Path("relativ.txt")), "absoluter Pfad"),
            (dict(attachments=(Path("relativ.pdf"),)), "absoluter Pfad"),
            (dict(message=Path(r"C:\Ordner',x\t.txt")), "message: die Zeichenfolge Hochkomma-Komma"),
        ]
        for kwargs, expected in cases:
            with self.subTest(kwargs=kwargs):
                with self.assertRaisesRegex(DraftError, expected):
                    self.build(**kwargs)

    def test_refusal_says_no_window_is_open(self):
        with self.assertRaises(DraftError) as caught:
            self.build('Vertrag "neu"')
        self.assertIs(caught.exception.window_open, False)


if __name__ == "__main__":
    unittest.main()
