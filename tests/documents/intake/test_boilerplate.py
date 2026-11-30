"""Shop boilerplate by file name ([beipack] of regeln/archivquellen.toml, BoilerplateNames): AGB, Widerruf,
Rücksendung, Datenschutz are left out of folder walks and of 'dokumente mails' as their own reported group,
never of a file named on the command line or put into the drop zone; --mit-beipack takes them. Whole words
only, never a substring. Invented names and data only."""
import json
import unittest
from pathlib import Path

from documents.intake.intake_case import IntakeCase
from documents.mailsource.mails_case import MailsCase
from finanzanalyse.documents.intake.boilerplate_names import BoilerplateNames
from finanzanalyse.documents.intake.intake_error import IntakeError
from finanzanalyse.documents.intake.source_rules import SourceRules
from finanzanalyse.documents.mailsource.attachment_filter import AttachmentFilter
REPO = Path(__file__).resolve().parents[3]
FULL = {"mail": {"ohne_absender": []}, "ordner": {"bankunterlagen": ["bank"], "bankunterlagen_gemischt": [],
                                                    "ausschluss": []},
        "freigabe": {"bankunterlagen_sha256": []}}
LABEL = BoilerplateNames.LABEL
SHOP = "Beispiel Shop <bestellung@shop.beispiel.example>"


def seeded() -> BoilerplateNames:
    return SourceRules.from_file(REPO / "regeln" / SourceRules.FILE_NAME).boilerplate


class BoilerplateNamesTest(unittest.TestCase):
    MATCH = ["AGB.pdf", "PEARL_AGB.pdf", "csl_agb_de.pdf", "Amazon-AGB_Basic.pdf", "Media_Markt_OnlineAGB.PDF",
             "AGB-2026-01.pdf", "AGBBeispielshop.pdf", "Allgemeine Geschäftsbedingungen.pdf",
             "AllgemeineGeschaeftsbedingungen.pdf", "Nutzungsbedingungen.pdf", "Lieferbedingungen_Shop.pdf",
             "Verkaufsbedingungen.pdf", "Widerrufsbelehrung.pdf", "Widerrufs-Belehrung.pdf", "Widerrufsformular.pdf",
             "Muster-Widerrufsformular.pdf", "MusterWiderrufsformular.pdf", "widerrufsrecht.pdf",
             "Widerrufsrecht-Beispielshop.pdf", "ruecksende-formular.pdf", "Rücksendeformular.pdf",
             "Datenschutz.pdf", "datenschutz_2026.pdf", "Datenschutzerklärung Beispielshop.pdf",
             "Datenschutzerklaerung.pdf", "Datenschutzhinweise.pdf", "Datenschutz-Hinweise.pdf"]
    NO_MATCH = ["Auftragbestaetigung.pdf", "Versicherungsbedingungen.pdf", "Vertragsbedingungen.pdf",
                "Tarifbedingungen.pdf", "Widerspruch.pdf", "Widerrufsbestaetigung.pdf", "Datenschutz-Auskunft.pdf",
                "Rechnung_4711.pdf", "Magbeispiel.pdf", "Bestellung.pdf", "", "2026.pdf"]

    def test_every_seeded_pattern_matches(self):
        rules = seeded()
        for name in self.MATCH:
            with self.subTest(name=name):
                self.assertIsNotNone(rules.match(name))
        for pattern in rules.words + rules.names:      # each pattern as a name of its own
            with self.subTest(pattern=pattern):
                self.assertEqual(rules.match(pattern.replace(" ", "_") + ".pdf"), pattern)

    def test_no_substring_hits(self):
        rules = seeded()
        for name in self.NO_MATCH:
            with self.subTest(name=name):
                self.assertIsNone(rules.match(name))

    def test_words_and_camel_case(self):
        self.assertEqual(BoilerplateNames.name_words("Media_Markt_OnlineAGB"), ("media", "markt", "online", "agb"))
        self.assertEqual(BoilerplateNames.name_words("AGBBasic2026"), ("agb", "basic"))
        self.assertEqual(BoilerplateNames.name_words("Rücksende-FORMULAR"), ("ruecksende", "formular"))
        self.assertEqual(BoilerplateNames.name_words("Auftragbestaetigung"), ("auftragbestaetigung",))
        names = BoilerplateNames(words=("agb",), names=("datenschutz",))
        self.assertEqual(names.match("Beispiel_OnlineAGB.pdf"), "agb")
        self.assertIsNone(names.match("Datenschutz_Auskunft.pdf"), "namen: the whole name only")

    def test_rules_file_key_is_optional_but_strict(self):
        self.assertFalse(SourceRules.from_data(FULL).boilerplate, "no [beipack]: no patterns")
        rules = SourceRules.from_data({**FULL, "beipack": {"woerter": ["AGB"]}})
        self.assertEqual((rules.boilerplate.words, rules.boilerplate.names), (("AGB",), ()))
        for data, fragment in (({**FULL, "beipack": {"muster": []}}, "[beipack] muster: unbekannter Schlüssel"),
                               ({**FULL, "beipack": {"woerter": "agb"}}, "Liste von Texten"),
                               ({**FULL, "beipack": {"namen": ["2026"]}}, "kein Wort aus Buchstaben")):
            with self.subTest(fragment=fragment):
                with self.assertRaises(IntakeError) as caught:
                    SourceRules.from_data(data)
                self.assertIn(fragment, str(caught.exception))

    def test_attachment_filter(self):
        f = AttachmentFilter(boilerplate=seeded())
        self.assertEqual(f.reason("AGB.pdf", "application/pdf", 10), AttachmentFilter.BOILERPLATE)
        self.assertIsNone(f.reason("Rechnung.pdf", "application/pdf", 10))
        self.assertEqual(f.reason("AGB.docx", "application/msword", 10), AttachmentFilter.BOILERPLATE,
                         "every wanted type is judged by its name")
        self.assertEqual(f.reason("AGB.rtf", "application/rtf", 10), AttachmentFilter.OTHER_TYPE)
        self.assertIsNone(AttachmentFilter().reason("AGB.pdf", "application/pdf", 10), "None: --mit-beipack")


class FolderBoilerplateTest(IntakeCase):
    def setUp(self):
        super().setUp()
        self.pdf(self.outside / "shop" / "Rechnung.pdf", "Erfundene Rechnung Nr. 1")
        self.pdf(self.outside / "shop" / "Media_Markt_OnlineAGB.PDF", "Erfundene AGB")
        self.pdf(self.outside / "shop" / "Widerrufsbelehrung.pdf", "Erfundene Belehrung")
        self.pdf(self.outside / "shop" / "Widerrufsbestaetigung.pdf", "Erfundene Bestätigung")

    def test_folder_walk_leaves_boilerplate_out_and_reports_it(self):
        _, out, _ = self.finanz("dokumente", "intake", str(self.outside), "--dry-run", "--json")
        data = json.loads(out)
        self.assertEqual(sorted(Path(f["quelle"]).name for f in data["dateien"]),
                         ["Rechnung.pdf", "Widerrufsbestaetigung.pdf"])
        self.assertEqual(sorted(Path(p).name for p in data["beipack_ausgelassen"]),
                         ["Media_Markt_OnlineAGB.PDF", "Widerrufsbelehrung.pdf"])
        self.assertEqual(data["fehlgeschlagen"], 0)
        out = self.run_ok("dokumente", "intake", str(self.outside), "--dry-run")
        self.assertIn(f"Ausgelassen: {LABEL}: 2 Datei(en) - kein Fehler", out)
        self.assertNotIn("Widerrufsbelehrung.pdf", out, "names only with --ausfuehrlich")
        out = self.run_ok("dokumente", "intake", str(self.outside), "--dry-run", "--ausfuehrlich")
        self.assertIn("Widerrufsbelehrung.pdf", out)
        out = self.run_ok("dokumente", "intake", str(self.outside))
        self.assertIn(f"Ausgelassen: {LABEL}: 2 Datei(en)", out)
        self.assertEqual(sorted(self.api_names()), ["Rechnung.pdf", "Widerrufsbestaetigung.pdf"])

    def test_flag_takes_them(self):
        self.run_ok("dokumente", "intake", str(self.outside), "--mit-beipack")
        self.assertEqual(len(self.api_names()), 4)

    def test_explicit_file_and_drop_zone_are_always_taken(self):
        self.run_ok("dokumente", "intake", str(self.outside / "shop" / "Widerrufsbelehrung.pdf"))
        self.drop("AGB.pdf", self.pdf(self.tmp / "agb" / "AGB.pdf", "Erfundene Shop-AGB").read_bytes())
        out = self.run_ok("dokumente", "intake")
        self.assertEqual(sorted(self.api_names()), ["AGB.pdf", "Widerrufsbelehrung.pdf"])
        self.assertNotIn(LABEL, out)


class MailBoilerplateTest(MailsCase):
    def setUp(self):
        super().setUp()
        self.index(self.mail("s1@example.de", "Ihre Rechnung zur Bestellung", SHOP,
                             [self.attachment("Rechnung_S.pdf", self.pdf_bytes("s.pdf")),
                              self.attachment("Widerrufsbelehrung.pdf", self.pdf_bytes("w.pdf")),
                              self.attachment("Allgemeine Geschäftsbedingungen.pdf", self.pdf_bytes("g.pdf"))]))

    def test_preview_group_and_json(self):
        data = self.mails_json("--dry-run")
        self.assertEqual(self.names(data), ["Rechnung_S.pdf"])
        mail_id = self.mail_id("s1@example.de")
        self.assertEqual(sorted(data["beipack_ausgelassen"]),
                         [f"Allgemeine Geschäftsbedingungen.pdf (Mail {mail_id})",
                          f"Widerrufsbelehrung.pdf (Mail {mail_id})"])
        self.assertEqual(data["mails"]["anhaenge_ausgelassen"], {})
        code, out, err = self.mails("--dry-run", "--ausfuehrlich")
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"Ausgelassen: {LABEL}: 2 Datei(en) - kein Fehler, mitnehmen mit --mit-beipack:", out)
        self.assertIn(f"  Widerrufsbelehrung.pdf (Mail {mail_id})", out)
        self.assert_no_staging()

    def test_real_run_reports_and_flag_takes_them(self):
        code, out, err = self.mails()
        self.assertEqual(code, 0, out + err)
        self.assertIn(f"Ausgelassen: {LABEL}: 2 Datei(en)", out)
        self.assertEqual(self.api_names(), ["Rechnung_S.pdf"])
        data = self.mails_json("--dry-run", "--mit-beipack")
        self.assertEqual(self.names(data), ["Allgemeine Geschäftsbedingungen.pdf", "Rechnung_S.pdf",
                                            "Widerrufsbelehrung.pdf"])
        self.assertEqual(data["beipack_ausgelassen"], [])


if __name__ == "__main__":
    unittest.main()
