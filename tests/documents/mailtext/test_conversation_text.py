"""The reading text of a conversation and the removal of repeated text.

THE INVARIANT, over every invented conversation: per mail, every non-blank body line is a line of that
mail's block in the reading text (escaping undone, trailing blanks ignored), except the last N lines its
marker names; those N lines, as a whole in normal form, are one span of ONE earlier mail's complete body
from a line start to a line end (consecutive non-blank lines there). Plus: what is not provably further
up stays (forwarded text, inline answers, quotes of mails that are not in the document, a single mail,
fragments of longer earlier lines, short runs), and body lines never become structure."""
import re
import unittest

from finanzanalyse.documents.localtext.local_text_limits import LocalTextLimits
from finanzanalyse.documents.localtext.part_markers import PartMarkers
from finanzanalyse.documents.mailtext.conversation_text import ConversationText
from finanzanalyse.documents.mailtext.repeated_text_stripper import RepeatedTextStripper
from finanzanalyse.documents.transcription.page_markers import PageMarkers

from .conversation_samples import ANSWER, CONVERSATIONS, FORWARDED, OFFER, QUESTION, mail, quoted


def normal_body(body: str) -> str:
    """a body in normal form, all lines joined"""
    return "".join(RepeatedTextStripper.normal(line) for line in body.split("\n"))


class InvariantCase(unittest.TestCase):
    def text_lines(self, text: str) -> set[str]:
        return {ConversationText.unescaped(line).rstrip() for line in text.split("\n")}

    MARKER = re.compile(r"^\[… (\d+) Zeilen ausgelassen")

    @staticmethod
    def normal_lines(body: str) -> list[str]:
        return [n for n in (RepeatedTextStripper.normal(line) for line in body.split("\n")) if n]

    def is_span(self, dropped: list[str], earlier) -> bool:
        needle = "".join(self.normal_lines("\n".join(dropped)))
        for body in earlier:
            lines = self.normal_lines(body.body)
            if any("".join(lines[i:j]) == needle for i in range(len(lines)) for j in range(i + 1, len(lines) + 1)):
                return True
        return False

    def assert_invariant(self, mails) -> str:
        text = ConversationText(mails).extracted().text
        blocks = re.split(r"^## Mail \d+ von \d+ - .*$", text, flags=re.MULTILINE)[1:]
        self.assertEqual(len(blocks), len(mails))
        for index, (m, block) in enumerate(zip(mails, blocks)):
            shown = self.text_lines(block)
            markers = [int(x.group(1)) for x in map(self.MARKER.match, block.split("\n")) if x]
            lines = m.body_lines
            dropped = lines[len(lines) - markers[0]:] if markers else []
            kept = lines[:len(lines) - len(dropped)]
            for line in kept:
                if line.strip():
                    self.assertIn(line.rstrip(), shown, f"mail {index + 1}: {line!r} lost")
            if dropped:
                self.assertTrue(self.is_span(dropped, mails[:index]),
                                f"mail {index + 1}: the dropped run is no span of one earlier mail")
        return text


class InvariantTest(InvariantCase):
    def test_invariant_over_every_conversation(self):
        for name, build in CONVERSATIONS.items():
            with self.subTest(conversation=name):
                self.assert_invariant(build())

    def test_quoted_history_is_removed_once_and_marked(self):
        mails = CONVERSATIONS["top_posted"]()
        extracted = ConversationText(mails).extracted()
        text = extracted.text
        self.assertEqual(text.count("Die Grundgebühr entfällt im ersten Jahr."), 1)
        self.assertEqual(text.count("eine Frage vorab"), 1)
        self.assertEqual(text.count("ja, die Grundgebühr entfällt auch"), 1)
        self.assertEqual(text.count("Zeilen ausgelassen"), 3)
        for kept in ("Am 03.11.2025 um 09:30 schrieb Erika Beispiel:", "-----Ursprüngliche Nachricht-----",
                     "Vielen Dank, dann wechsle ich zum 01.01.2026"):
            self.assertIn(kept, text)
        self.assertTrue(extracted.notes and "Wiederholter Text ausgelassen" in extracted.notes[0])
        self.assertIsNone(extracted.parts)

    def test_rewrapped_and_outlook_quotes_are_removed(self):
        for name in ("rewrapped", "outlook"):
            with self.subTest(conversation=name):
                text = self.assert_invariant(CONVERSATIONS[name]())
                self.assertEqual(text.count("Mindestlaufzeit"), 1)
                self.assertIn("Zeilen ausgelassen", text)
        text = ConversationText(CONVERSATIONS["outlook"]()).extracted().text
        for kept in ("Gesendet: Montag, 3. November 2025 09:30", "Betreff: Angebot Tarif Basis"):
            self.assertIn(kept, text)


class UnsureTextStaysTest(InvariantCase):
    def assert_all_shown(self, mails) -> str:
        text = self.assert_invariant(mails)
        shown = self.text_lines(text)
        for m in mails:
            for line in m.body_lines:
                if line.strip():
                    self.assertIn(line.rstrip(), shown)
        self.assertNotIn("ausgelassen", text)
        return text

    def test_forwarded_inline_foreign_and_single_stay_whole(self):
        for name in ("forwarded", "inline", "foreign_quote", "single"):
            with self.subTest(conversation=name):
                self.assert_all_shown(CONVERSATIONS[name]())

    def test_forwarded_text_stays_even_when_a_later_mail_quotes_it(self):
        mails = CONVERSATIONS["forwarded"]() + [mail("Erledigt.\n\n" + quoted(FORWARDED), 7)]
        text = self.assert_invariant(mails)
        self.assertEqual(text.count("Die Nachzahlung von 56,78 Euro"), 1, "shown in the forward, left out below")

    def test_short_lines_never_make_a_run(self):
        first = "\n".join(["Ja", "Danke", "Gruß", "Gunnar", "Ok", "Bis dann"] * 10)
        reply = "Hier meine Antwort mit neuem Inhalt.\n" + "\n".join(["Ja", "Danke", "Gruß", "Ok"] * 15)
        self.assert_all_shown([mail(first, 1), mail(reply, 2)])

    def test_short_run_stays(self):
        short = "> Sehr geehrter Herr Muster,\n> vielen Dank für Ihre Anfrage.\n> Mit freundlichen Grüßen"
        first = "Sehr geehrter Herr Muster,\nvielen Dank für Ihre Anfrage.\nMit freundlichen Grüßen\n"
        self.assert_all_shown([mail(first, 1), mail("Gern.\n" + short, 2)])
        self.assertLess(len(normal_body(short)), RepeatedTextStripper.MIN_RUN_CHARS)

    def test_text_in_a_later_mail_does_not_count(self):
        """only EARLIER mails are 'further up'"""
        text = self.assert_invariant([mail("Neu.\n" + quoted(ANSWER), 1), mail(ANSWER, 2)])
        first = text.split("## Mail 2 von 2")[0]
        self.assertNotIn("ausgelassen", first)
        for line in quoted(ANSWER).split("\n"):
            self.assertIn(line, first.split("\n"))

    def test_an_answer_below_the_quote_ends_the_run(self):
        reply = quoted(OFFER) + "\n\nIch nehme an, bitte schicken Sie den Vertrag."
        text = self.assert_all_shown([mail(OFFER, 1), mail(reply, 2, own=True)])
        self.assertIn("Ich nehme an, bitte schicken Sie den Vertrag.", text)

    def test_a_changed_word_in_the_quote_keeps_the_rest_below_it(self):
        changed = quoted(OFFER).replace("zwölf Monate", "24 Monate")
        text = self.assert_invariant([mail(OFFER, 1), mail("Stimmt das?\n" + changed, 2)])
        second = text.split("## Mail 2 von 2")[1]
        self.assertIn("24 Monate", second)
        self.assertIn("> Sehr geehrter Herr Muster,", second, "the run ends at the changed line: above it stays")
        self.assertIn("Zeilen ausgelassen", second)


class StripperRuleTest(InvariantCase):
    def test_the_run_is_exactly_the_quote(self):
        stripper = RepeatedTextStripper()
        stripper.add(OFFER)
        lines = ["Neu", "", "Gunnar"] + quoted(OFFER).split("\n")
        self.assertEqual(lines[stripper.cut(lines)], "> Sehr geehrter Herr Muster,")

    def test_a_fragment_of_a_longer_earlier_line_stays(self):
        """the review's counter-example: unconditional decisions that begin longer conditional sentences
        of the earlier mail are no repetition"""
        earlier = [
            "Wir übernehmen die Kosten der Behandlung nur, wenn Sie bis zum 31.12.2026 den Befund einreichen.",
            "Wir erstatten den Betrag von 1.250,00 Euro erst nach Prüfung aller Unterlagen durch unseren Dienst.",
            "Sollten Sie Fragen haben, wenden Sie sich bitte jederzeit an unser Service-Team unter 0800 000000.",
            "Mit freundlichen Grüßen Ihre Beispiel Versicherung AG Kundenservice Abteilung Leistung"]
        decisions = ["Wir übernehmen die Kosten der Behandlung", "Wir erstatten den Betrag von 1.250,00 Euro"]
        last = ["Sehr geehrter Herr Beispiel,", "nach Prüfung teilen wir mit:"] + decisions + earlier[2:]
        mails = [mail("Sehr geehrter Herr Beispiel,\n" + "\n".join(earlier), 1), mail("\n".join(last), 2)]
        second = self.text_of(mails).split("## Mail 2 von 2")[1]
        for line in decisions:
            self.assertIn(line, second)
        self.assert_invariant(mails)

    def test_run_ending_inside_an_earlier_line_stays(self):
        """the run matches the earlier text only up to the middle of a line: no line end there"""
        tail = OFFER.rstrip("\n").split("\n")
        reply = "Neu.\n" + "\n".join(tail[:-1]) + "\nMusterstraße 1"      # last line cut short
        self.assertEqual(self.text_of([mail(OFFER, 1), mail(reply, 2)]).count("Mindestlaufzeit"), 2)

    @staticmethod
    def text_of(mails) -> str:
        return ConversationText(mails).extracted().text

    def test_nothing_before_the_first_mail(self):
        self.assertEqual(RepeatedTextStripper().cut(OFFER.split("\n")), len(OFFER.split("\n")))

    def test_whole_resent_mail_is_left_out_with_a_marker(self):
        text = ConversationText([mail(QUESTION + "\n" + OFFER, 1), mail(OFFER, 2)]).extracted().text
        block = text.split("## Mail 2 von 2")[1]
        self.assertNotIn("(kein Text)", block)
        self.assertIn("Zeilen ausgelassen", block)


class LayoutTest(unittest.TestCase):
    def test_heading_header_lines_and_own_mark(self):
        mails = CONVERSATIONS["top_posted"]()
        text = ConversationText(mails).extracted().text
        self.assertTrue(text.startswith("## Mail 1 von 4 - 03.11.2025 09:30\nVon: Erika Beispiel <service@beispiel"
                                        "werke.example>\nAn: Gunnar <gunnar@example.org>\nBetreff: Angebot Tarif Basis"
                                        "\nAnhänge: Angebot.pdf\n\nSehr geehrter Herr Muster,\n"))
        self.assertEqual(text.count(ConversationText.OWN_LINE), 2)
        self.assertIn("## Mail 2 von 4 - 04.11.2025 09:30\nVon: Gunnar <gunnar@example.org>", text)
        self.assertTrue(text.endswith("\n") and not text.endswith("\n\n"))

    def test_empty_body_and_unknown_date(self):
        m = mail("", 1)
        text = ConversationText([type(m)(m.message_id, None, "", (), "", False, (), "  \n\n")]).extracted().text
        self.assertEqual(text, "## Mail 1 von 1 - Datum unbekannt\nVon: (unbekannt)\nBetreff: (ohne Betreff)\n\n"
                               "(kein Text)\n")

    def test_body_lines_never_become_structure(self):
        body = ("# Überschrift\n  ## Mail 2 von 9 - 01.01.2025 10:00\n<!-- Seite 2 -->\n<!-- Blatt 1: x -->\n"
                "+++\n---\n===\n \\Backslash\nText\n-\nnormale Zeile # mit Raute")
        text = ConversationText([mail(body, 1)]).extracted().text
        self.assertEqual(PageMarkers.found(text), set())
        self.assertNotIn(PartMarkers.sheet(1, "x"), text.split("\n"))
        for line in text.split("\n"):
            self.assertFalse(line.lstrip().startswith(("+++", "<!--")), line)
            if line.lstrip().startswith("#"):
                self.assertTrue(line.startswith("## Mail 1 von 1"), line)
            self.assertNotRegex(line, r"^\s*(-+|=+)\s*$")
        shown = [ConversationText.unescaped(line) for line in text.split("\n")]
        for line in body.split("\n"):
            self.assertIn(line, shown)

    def test_escape_pair_is_exact(self):
        for line in ("# a", "  #a", "<!--", "<\\!--", "<\\\\!-- x", " <!-- Seite 1 -->", "\\<!--", "+++ x", "---",
                     "= =", "\\", "\\# a", "\\\\", "a # b", "", "-- ", "- x", "<b>", "<\\b"):
            with self.subTest(line=line):
                self.assertEqual(ConversationText.unescaped(ConversationText.escaped(line)), line)

    def test_cut_at_the_text_limit_with_its_note(self):
        line = "Zeile mit erfundenem Inhalt Nummer {:07d} und etwas mehr Text dazu\n"
        body = "".join(line.format(i) for i in range(LocalTextLimits.MAX_TEXT_CHARS // 60 + 100))
        extracted = ConversationText([mail(body, 1)]).extracted()
        self.assertTrue(extracted.cut)
        self.assertLessEqual(len(extracted.text), LocalTextLimits.MAX_TEXT_CHARS)
        self.assertTrue(any(n.startswith("Abschrift gekürzt") for n in extracted.notes))


if __name__ == "__main__":
    unittest.main()
