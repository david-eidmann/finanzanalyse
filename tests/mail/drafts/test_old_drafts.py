"""Old drafts in the drafts folder ([mail] old_draft_days, default 60) are shown after 'mail entwurf speichern'
(also --dry-run) and in 'mail entwurf liste' - also Gunnar's own, head lines only. Fake Thunderbird (draft_case.py),
invented addresses and texts."""
import datetime as dt
import json
import unittest
from unittest import mock

from papierkram.mail.drafts.draft_tools import DraftTools
from mail.drafts.draft_case import RECIPIENT, DraftCase

OLD_BODY = "Hallo Verein,\n\nanbei mein geheimer Vorschlag.\n"


class OldDraftsTest(DraftCase):
    def own_draft(self, key: str, subject: str, days_ago: int, to: str = "verein@beispiel.example") -> None:
        """a draft Gunnar wrote himself (not in the book)"""
        self.profile.append(self.drafts_mbox, self.message(f"{key}@example.de", subject, OLD_BODY, to=to,
                                                           when=dt.datetime.now() - dt.timedelta(days=days_ago)))

    def test_dry_run_shows_old_own_drafts_oldest_first_without_text(self):
        self.own_draft("alt1", "Mitgliedsbeitrag", 70)
        self.own_draft("alt2", "Kündigung Zeitschrift", 120)
        self.own_draft("neu", "Frisch", 10)
        code, out, err = self.save("Vertrag 4711 prüfen", "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Alte Entwürfe: 2 im Entwurfsordner, älter als 60 Tage (älteste zuerst):", out)
        lines = out.splitlines()
        first = next(i for i, line in enumerate(lines) if "Kündigung Zeitschrift" in line)
        second = next(i for i, line in enumerate(lines) if "Mitgliedsbeitrag" in line)
        self.assertLess(first, second)
        self.assertIn("imap.example.de  an verein@beispiel.example  „Kündigung Zeitschrift“", lines[first])
        self.assertNotIn("Nr.", lines[first])
        self.assertNotIn("Frisch", out)
        self.assertNotIn("geheimer Vorschlag", out)
        self.assertIn("Gunnar diese Entwürfe vorlegen und fragen", out)
        self.assertEqual(self.thunderbird.arguments, [])

    def test_no_old_drafts_no_block(self):
        self.own_draft("neu", "Frisch", 59)
        code, out, _ = self.save()
        self.assertEqual(code, 0)
        self.assertNotIn("Alte Entwürfe", out)

    def test_book_drafts_carry_their_number_and_liste_json_has_its_own_field(self):
        self.assertEqual(self.save()[0], 0)
        self.own_draft("alt1", "Mitgliedsbeitrag", 30)
        later = dt.datetime.now() + dt.timedelta(days=61)
        with mock.patch.object(DraftTools, "now", staticmethod(lambda: later)):
            code, out, _ = self.cli("mail", "entwurf", "liste")
            listing = json.loads(self.cli("mail", "entwurf", "liste", "--json")[1])
        self.assertEqual(code, 0)
        self.assertIn(f"an {RECIPIENT}  „Vertrag 4711 prüfen“  (Nr. 1)", out)
        self.assertEqual([(d["betreff"], d["nr"]) for d in listing["alte_entwuerfe"]],
                         [("Mitgliedsbeitrag", None), ("Vertrag 4711 prüfen", 1)])
        self.assertEqual([e["nr"] for e in listing["entwuerfe"]], [1])
        self.assertEqual(set(listing["alte_entwuerfe"][0]), {"datum", "konto", "ordner", "an", "betreff", "nr"})

    def test_block_is_capped(self):
        for i in range(12):
            self.own_draft(f"alt{i}", f"Alter Entwurf {i:02d}", 100 + i)
        code, out, _ = self.save("Vertrag 4711 prüfen", "--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("Alte Entwürfe: 12 im Entwurfsordner", out)
        self.assertEqual(sum("„Alter Entwurf" in line for line in out.splitlines()), 10)
        self.assertIn("… und 2 weitere", out)
        self.assertIn("Alter Entwurf 11", out)          # the oldest is shown

    def test_limit_comes_from_settings(self):
        self.own_draft("alt1", "Mitgliedsbeitrag", 40)
        settings = self.data / "settings.toml"
        original = settings.read_bytes()
        settings.write_bytes(original + b"old_draft_days = 30\n")      # the [mail] table is the last one
        code, out, err = self.save("Vertrag 4711 prüfen", "--dry-run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("älter als 30 Tage", out)
        settings.write_bytes(original + b"old_draft_days = 0\n")
        code, _, err = self.save("Vertrag 4711 prüfen", "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("old_draft_days = 0", err)

    def test_liste_with_empty_book_needs_no_index(self):
        code, out, _ = self.cli("mail", "entwurf", "liste", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"entwuerfe": [], "alte_entwuerfe": [], "alte_ab_tagen": 60})


if __name__ == "__main__":
    unittest.main()
