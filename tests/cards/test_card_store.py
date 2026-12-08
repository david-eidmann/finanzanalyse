"""Reading, writing and checking card files; editing through CardEditor and CardAssignments."""
import datetime
import unittest

from cards.card_case import NEW_IBAN, OLD_IBAN, OTHER_IBAN, CardCase
from papierkram.cards.card_assignments import CardAssignments
from papierkram.cards.card_error import CardError
from papierkram.cards.card_schema import CardSchema


class CardStoreTest(CardCase):
    def write(self, folder, name, text):
        path = self.store.root / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_round_trip_normalises_and_keeps_free_fields_and_comments(self):
        self.write("personen", "mutter.toml",
                   '# von Hand: Angaben aus dem Familienbuch\n'
                   'vorname = "Erika"\nnachname = "Muster"\ngeburtsdatum = "02.01.1952"\n'
                   'lieblingsfarbe = "blau"  # frei\n\n[rente]\nnummer = "12 345678 M 001"\n')
        card = self.store.get("mutter")
        self.assertEqual(card.get("geburtsdatum"), datetime.date(1952, 1, 2))
        self.assertEqual(card.extras(), {"lieblingsfarbe": "blau", "rente": {"nummer": "12 345678 M 001"}})
        updated, changed = self.editor.update("mutter", {"ort": "Musterstadt"})
        self.assertEqual(changed, ["ort"])
        text = updated.path.read_text(encoding="utf-8")
        self.assertIn("# von Hand: Angaben aus dem Familienbuch", text)
        self.assertIn("# frei", text)
        self.assertIn("geburtsdatum = 1952-01-02", text)
        self.assertIn("[rente]", text)
        again = self.store.get("mutter")
        self.assertEqual(again.values, updated.values)
        self.assertEqual(text.count("# Karte (papierkram karten"), 1, "the header is not duplicated")
        self.assertEqual(list(self.store.root.rglob("temp_*")), [])

    def test_faulty_files_name_file_and_field(self):
        cases = [
            ("konten", "a.toml", f'iban = "{OLD_IBAN[:-1]}9"', "Feld 'iban'"),
            ("konten", "b.toml", 'bic = "XX"', "Feld 'bic'"),
            ("konten", "c.toml", 'art = "bausparen"', "Feld 'art'"),
            ("personen", "d.toml", 'geburtsdatum = "31.02.1950"', "Feld 'geburtsdatum'"),
            ("personen", "e.toml", 'kuerzel = "anders"', "Feld 'kuerzel'"),
            ("personen", "f.toml", 'vorname = ', "kein gültiges TOML"),
            ("personen", "Gross.toml", 'vorname = "X"', "kein gültiges Kürzel"),
            ("personen", "h.toml", 'steuer_id = "123"', "Feld 'steuer_id'"),
        ]
        for folder, name, text, expected in cases:
            with self.subTest(name=name):
                path = self.write(folder, name, text)
                with self.assertRaises(CardError) as caught:
                    self.store.all()
                self.assertIn(expected, str(caught.exception))
                self.assertIn(str(path), str(caught.exception))
                path.unlink()

    def test_kuerzel_and_iban_are_unique_across_cards(self):
        self.write("personen", "x.toml", 'vorname = "A"')
        self.write("konten", "x.toml", 'art = "giro"')
        with self.assertRaisesRegex(CardError, "Kürzel 'x' gibt es zweimal"):
            self.store.all()
        (self.store.root / "konten" / "x.toml").unlink()
        self.account("eins", iban=OLD_IBAN)
        with self.assertRaisesRegex(CardError, "steht auf zwei Karten"):
            self.account("zwei", alte_iban=[OLD_IBAN])

    def test_iban_stored_compact_current_not_among_former(self):
        card = self.account(iban=" ".join(NEW_IBAN[i:i + 4] for i in range(0, 22, 4)).lower(),
                            alte_iban=[OLD_IBAN, NEW_IBAN])
        self.assertEqual(card.get("iban"), NEW_IBAN)
        self.assertEqual(card.get("alte_iban"), [OLD_IBAN])

    def test_holders_must_exist_and_block_removal(self):
        with self.assertRaisesRegex(CardError, "keine Personenkarte vater"):
            self.account(inhaber=["vater"])
        father = self.person()
        self.account(inhaber=["vater"], iban=OTHER_IBAN)
        with self.assertRaisesRegex(CardError, "Inhaber von erfundenbank_giro"):
            self.editor.remove(father)
        self.editor.update("erfundenbank_giro", {"inhaber": None})
        self.editor.remove(father)
        self.assertIsNone(self.store.find("vater"))

    def test_create_refuses_existing_and_bad_kuerzel(self):
        self.person()
        with self.assertRaisesRegex(CardError, "gibt es schon"):
            self.person()
        with self.assertRaisesRegex(CardError, "kein gültiges Kürzel"):
            self.person("Vater Muster")

    def test_get_by_role(self):
        self.person("hans", rolle="vater")
        self.assertEqual(self.store.get("vater").key, "hans")
        self.person("hans2", rolle="Vater")
        with self.assertRaisesRegex(CardError, "mehrere Karten"):
            self.store.get("vater")
        with self.assertRaisesRegex(CardError, "keine Karte 'opa'"):
            self.store.get("opa")

    def test_update_without_change_writes_nothing(self):
        card = self.person()
        before = card.path.stat().st_mtime_ns
        _card, changed = self.editor.update("vater", {"vorname": "Hans"})
        self.assertEqual(changed, [])
        self.assertEqual(card.path.stat().st_mtime_ns, before)


class CardAssignmentsTest(unittest.TestCase):
    def test_lists_by_comma_and_repetition_empty_removes(self):
        parse = CardAssignments(CardSchema.of("person")).parse
        self.assertEqual(parse(["aliase=H. Muster, Hansi", "aliase=Hans M.", "notiz=", "hobby=Angeln, Lesen"]),
                         {"aliase": ["H. Muster", "Hansi", "Hans M."], "notiz": None, "hobby": "Angeln, Lesen"})
        self.assertEqual(parse(["aliase="]), {"aliase": None})

    def test_refusals(self):
        parse = CardAssignments(CardSchema.of("konto")).parse
        for args, text in ((["iban"], "feld=wert"), (["kuerzel=x"], "Kürzel"), (["Feld=x"], "feld=wert"),
                           (["zweck=a", "zweck=b"], "zweimal")):
            with self.subTest(args=args):
                with self.assertRaisesRegex(CardError, text):
                    parse(args)


if __name__ == "__main__":
    unittest.main()
