import unittest

from finanzanalyse.analysis.name_normalizer import NameNormalizer
from finanzanalyse.analysis.name_similarity import NameSimilarity


class NameNormalizerTest(unittest.TestCase):
    def setUp(self):
        self.n = NameNormalizer()

    def test_card_terminal_noise_removed(self):
        for raw in ("VIELEN DANK MUSTERMARKT MEIER//MUSTERSTADT/DE",
                    "MUSTERMARKT Meier/Musterweg 5a/Musterstadt/DE",
                    "VIELEN DANK MUSTERMARKT MEIER",
                    "077 MUSTERMARKT MEIER SAGT DANKE",
                    "MUSTERMARKT MEIER - sagt Danke 077//MUSTERSTADT/DE",
                    "Mustermarkt Meier FIL. 17 GIR 69012345//MUSTER- STADT/DE",
                    "MUSTERMARKT MEIER SAGT DANKE. 44400999/Musterallee 1/Musterstadt /DE",
                    "Mustermarkt Meier/Via Esempio 3/Esempio/IT/1",
                    "MUSTERMARKT MEIER DANKT FUER IHREN KAUF."):
            self.assertEqual("mustermarkt meier", self.n.normalize(raw), raw)

    def test_umlauts_and_sharp_s_meet(self):
        variants = ["Bäckerei Groß", "Baeckerei Gross", "Backerei Gros", "BAECKEREI GROSS"]
        self.assertEqual({"backerei gros"}, {self.n.normalize(v) for v in variants})

    def test_legal_forms_removed(self):
        for raw in ("Muster GmbH", "Muster AG", "Muster GmbH & Co. KG", "Muster e.V.", "Muster S.a r.l.",
                    "Muster S.a.r.l. et Cie S.C.A", "Muster Ltd.", "Muster Limited", "Muster UG (haftungsbeschränkt)",
                    "Muster SE", "MUSTER GMBH", "Muster GmbH . Co. KG"):
            self.assertEqual("muster", self.n.normalize(raw), raw)

    def test_address_after_blank_run_cut(self):
        self.assertEqual("musterwerke", self.n.normalize("Musterwerke GmbH" + " " * 30 + "Musterstr. 1"))

    def test_trailing_blanks_do_not_matter(self):
        self.assertEqual(self.n.normalize("Musterstrom AG"), self.n.normalize("Musterstrom AG      "))

    def test_damaged_umlaut_pattern(self):
        self.assertIsNone(self.n.damage_pattern("Mustermann"))
        pattern = self.n.damage_pattern("M�ller Werkzeug")
        self.assertTrue(pattern.match(self.n.normalize("Müller Werkzeug")))
        self.assertFalse(pattern.match("mailer werkzeug x"))

    def test_atm_withdrawal(self):
        self.assertEqual("geldautomat", self.n.normalize("GA NR00001234 BLZ12345678 0"))

    def test_only_noise_keeps_bare_text(self):
        self.assertEqual("gmbh", self.n.normalize("GmbH"))

    def test_display_title_cases_capitals(self):
        self.assertEqual("Mustermarkt Meier", self.n.display("VIELEN DANK MUSTERMARKT MEIER//MUSTERSTADT/DE"))
        self.assertEqual("Musterbau GmbH & Co. KG", self.n.display("MUSTERBAU GMBH & CO. KG"))

    def test_display_keeps_mixed_case_and_legal_forms(self):
        self.assertEqual("Musterverein e.V.", self.n.display("Musterverein e.V."))
        self.assertEqual("Muster & Partner GmbH", self.n.display("Muster . Partner GmbH"))
        self.assertEqual("Mustermarkt Meier", self.n.display("MUSTERMARKT Meier/Musterweg 5a/Musterstadt/DE"))

    def test_legal_form_end_cuts_a_company_name_out_of_running_text(self):
        for text, name in (("Muster Versand GmbH Rechnung 12", "Muster Versand GmbH"),
                           ("Musterhandel (GmbH & Co KG) RF123", "Musterhandel (GmbH & Co KG)"),
                           ("Musterverein e.V. Beitrag 2020", "Musterverein e.V.")):
            self.assertEqual(name, text[:self.n.legal_form_end(text, 6)])
        self.assertIsNone(self.n.legal_form_end("GmbH Muster Rechnung", 6))          # no word before it
        self.assertIsNone(self.n.legal_form_end("eins zwei drei vier fuenf sechs AG", 6))
        self.assertIsNone(self.n.legal_form_end("Erika Beispiel Fahrrad", 6))


class NameSimilarityTest(unittest.TestCase):
    def setUp(self):
        self.s = NameSimilarity()

    def test_related(self):
        for a, b in (("holz muster", "holzmuster"), ("holzwerk muster", "holzwerg muster"),
                     ("musterkauf", "musterkauf gute preise"),
                     ("stadt musterhausen abt", "stadt musterhausen stadtkase"),
                     ("nmv servicegesellschaft", "nord muster verkehrsverbund servicegesellschaft")):
            self.assertTrue(self.s.related(a, b), (a, b))

    def test_unrelated(self):
        for a, b in (("dr erika muster", "dr erika beispiel zahnarzt"), ("brunnen apotheke", "linden apotheke markt"),
                     ("biomarkt", "die jugendherbergen")):
            self.assertFalse(self.s.related(a, b), (a, b))


if __name__ == "__main__":
    unittest.main()
