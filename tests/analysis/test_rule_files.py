import textwrap

from analysis.category_fixture import CATEGORIES, RULES
from finanzanalyse.analysis.analysis_error import AnalysisError
from finanzanalyse.analysis.rule_files import RuleFiles
from finanzanalyse.analysis.rules_root import RulesRoot
from support.scratch_dirs import TempDirTestCase


class RuleFilesTest(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.root = RulesRoot(self.tmp / "regeln")
        self.root.path.mkdir()

    def load(self, categories=CATEGORIES, rules=RULES):
        self.root.categories_file.write_text(textwrap.dedent(categories), encoding="utf-8")
        self.root.rules_file.write_text(textwrap.dedent(rules), encoding="utf-8")
        return RuleFiles(self.root).load()

    def assert_error(self, file, key, fragment, categories=CATEGORIES, rules=RULES):
        with self.assertRaises(AnalysisError) as cm:
            self.load(categories, rules)
        message = str(cm.exception)
        self.assertIn(file, message)
        if key:
            self.assertIn(f"'{key}'", message)
        self.assertIn(fragment, message)

    def test_valid_files(self):
        rs = self.load()
        kfz = rs.category("Versicherung/Kfz")
        self.assertEqual((kfz.kind, kfz.role, kfz.fixed, kfz.insurance_kind), ("expense", "versicherung", True, "kfz"))
        self.assertEqual(rs.category("Darlehen/Rate").role, "darlehen_rate")
        self.assertEqual(rs.category("Darlehen/Rate").kind, "transfer", "inherited from the parent")
        self.assertFalse(rs.category("Lebensmittel/Bäcker").fixed)
        self.assertEqual(rs.unclear.path, "Unklar")
        self.assertEqual([r.name for r in rs.rules], ["Rate", "Eigene Konten", "Kfz Muster", "Bäcker", "Markt"])
        self.assertEqual([r.position for r in rs.rules], [1, 2, 3, 4, 5])

    def test_all_rule_keys(self):
        rs = self.load(rules="""
            [[regel]]
            name = "Alles"
            kategorie = "Lebensmittel"
            gegenpartei = 'markt'
            ueber = 'paypal'
            zweck = 'einkauf'
            buchungstext = 'lastschrift'
            glaeubiger_id = "de98 zzz 0999"
            iban = "de02 1203 0000 0000 2020 51"
            mandat = "M-1"
            richtung = "soll"
            konto_art = "giro"
            eigenes_gegenkonto = "beliebig"
            betrag_min = "-50,00"
            betrag_max = "0,00"
            """)
        r = rs.rules[0]
        self.assertEqual((r.creditor_id, r.counterparty_iban, r.mandate_reference),
                         ("DE98ZZZ0999", "DE02120300000000202051", "M-1"))
        self.assertEqual((r.direction, r.account_kind, r.own_account_kind), ("debit", "giro", "any"))
        self.assertEqual((r.amount_min_cents, r.amount_max_cents), (-5000, 0))
        self.assertEqual(len(r.conditions()), 12)

    def test_unknown_category_path_names_close_matches(self):
        rs = self.load()
        with self.assertRaisesRegex(AnalysisError, "Versicherung/Kfz"):
            rs.category("Versicherung/KFZ-Haftpflicht")

    def test_broken_category_file(self):
        cases = [
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\nfarbe = "rot"\n', "farbe",
             "unbekannter Schlüssel"),
            ('[[kategorie]]\nname = "A"\nart = "kosten"\nrolle = "konsum"\n', "art", "unbekannter Wert"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "luxus"\n', "rolle", "unbekannte Rolle"),
            ('[[kategorie]]\nname = "A/B"\n', "name", "Oberkategorie 'A' muss vorher"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\n'
             '[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\n', "name", "doppelt"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\n[[kategorie]]\nname = "A/B"\n'
             '[[kategorie]]\nname = "A/B/C"\n', "name", "höchstens 2 Ebenen"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\nversicherungsart = "kfz"\n',
             "versicherungsart", "nur bei rolle"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "versicherung"\nversicherungsart = "auto"\n',
             "versicherungsart", "unbekannter Wert"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\nfix = "ja"\n', "fix", "true oder false"),
            ('[[kategorie]]\nname = "A"\nrolle = "konsum"\n', "art", "fehlt"),
            ('[[kategorie]]\nname = "A"\nart = "ausgabe"\nrolle = "konsum"\n', "rolle", "genau eine Kategorie"),
            ('[[kategori]]\nname = "A"\n', "kategori", "unbekannter Schlüssel"),
            ('[[kategorie]\nname = "A"\n', "", "kein gültiges TOML"),
        ]
        unclear = '[[kategorie]]\nname = "Unklar"\nart = "neutral"\nrolle = "unklar"\n'
        for text, key, fragment in cases:
            with self.subTest(key=key, fragment=fragment):
                body = text if fragment in ("genau eine Kategorie", "kein gültiges TOML") or "kategori]]" in text \
                    else text + unclear
                self.assert_error("kategorien.toml", key, fragment, categories=body, rules="")

    def test_two_unclear_categories(self):
        self.assert_error("kategorien.toml", "rolle", "genau eine", rules="", categories=CATEGORIES +
                          '[[kategorie]]\nname = "Offen"\nart = "neutral"\nrolle = "unklar"\n')

    def test_broken_rule_file(self):
        cases = [
            ('name = "R"\nkategorie = "Lebensmittel"\ngegenpartei = "x"\nprioritaet = 1\n', "prioritaet",
             "unbekannter Schlüssel"),
            ('name = "R"\nkategorie = "Lebensmittel"\ngegenpartei = "(offen"\n', "gegenpartei", "regulärer Ausdruck"),
            ('name = "R"\nkategorie = "Lebensmittel"\nzweck = "[a-"\n', "zweck", "regulärer Ausdruck"),
            ('name = "R"\nkategorie = "Freizeit"\ngegenpartei = "x"\n', "kategorie", "unbekannte Kategorie"),
            ('name = "R"\nkategorie = "Lebensmittel"\n', "", "mindestens eine Bedingung"),
            ('name = "R"\nkategorie = "Lebensmittel"\nrichtung = "soll"\n', "", "mindestens eine Bedingung"),
            ('name = "R"\nkategorie = "Lebensmittel"\nrichtung = "raus"\ngegenpartei = "x"\n', "richtung",
             "unbekannter Wert"),
            ('name = "R"\nkategorie = "Lebensmittel"\nkonto_art = "tagesgeld"\n', "konto_art", "unbekannter Wert"),
            ('name = "R"\nkategorie = "Lebensmittel"\neigenes_gegenkonto = "bausparen"\n', "eigenes_gegenkonto",
             "unbekannte Konto-Art"),
            ('name = "R"\nkategorie = "Lebensmittel"\nbetrag_min = "12.50"\n', "betrag_min", "Betrag"),
            ('name = "R"\nkategorie = "Lebensmittel"\nbetrag_min = "5,00"\nbetrag_max = "1,00"\n', "betrag_min",
             "größer als betrag_max"),
            ('name = "R"\nkategorie = "Lebensmittel"\ngegenpartei = 3\n', "gegenpartei", "Text"),
            ('kategorie = "Lebensmittel"\ngegenpartei = "x"\n', "name", "fehlt"),
        ]
        for body, key, fragment in cases:
            with self.subTest(key=key, fragment=fragment):
                self.assert_error("regeln.toml", key, fragment, rules="[[regel]]\n" + body)
                if key not in ("", "name"):
                    with self.assertRaisesRegex(AnalysisError, "'R'"):
                        self.load(rules="[[regel]]\n" + body)

    def test_duplicate_rule_name(self):
        rule = '[[regel]]\nname = "R"\nkategorie = "Lebensmittel"\ngegenpartei = "x"\n'
        self.assert_error("regeln.toml", "name", "doppelt", rules=rule + rule)

    def test_missing_file(self):
        self.root.categories_file.write_text(textwrap.dedent(CATEGORIES), encoding="utf-8")
        with self.assertRaisesRegex(AnalysisError, "regeln.toml: Datei fehlt"):
            RuleFiles(self.root).load()
