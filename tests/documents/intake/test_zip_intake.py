"""ZIP archives through the whole intake (Intake.run unpacks them into its staging): members archived with
their place in the archive as provenance, the archive leaves the drop zone only when nothing of it can get
lost, bank statements inside an archive never reach the API, --lokal members are never sent, a preview
stores and sends nothing, an archive over a limit is one failed entry. Invented data."""
import io
import json
import zipfile
from pathlib import Path
from unittest import mock

from documents.intake.test_local_types import INVOICE_ROWS, LocalTypesCase, xlsx
from documents.mailsource.mails_case import MailsCase
from papierkram.documents.intake.zip_limits import ZipLimits
from papierkram.documents.intake.zip_staging import ZipStaging


def zip_of(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class ZipIntakeCase(LocalTypesCase):
    def pdf_bytes(self, *lines: str) -> bytes:
        return self.pdf(self.tmp / "werkstatt" / f"{abs(hash(lines))}.pdf", *lines).read_bytes()

    def package(self) -> tuple[bytes, dict[str, bytes]]:
        """a.pdf, r.xlsx, tool.py and alt.zip with innen.pdf; returns the zip and the three documents"""
        docs = {"Belege/a.pdf": self.pdf_bytes("Erfundene Rechnung 1", "Betrag 12,00 EUR"),
                "r.xlsx": xlsx(self.tmp / "werkstatt" / "r.xlsx", INVOICE_ROWS).read_bytes(),
                "alt.zip!/innen.pdf": self.pdf_bytes("Erfundener Brief", "Termin 01.12.2026")}
        data = zip_of({"Belege/a.pdf": docs["Belege/a.pdf"], "r.xlsx": docs["r.xlsx"], "tool.py": b"print(1)\n",
                       "alt.zip": zip_of({"innen.pdf": docs["alt.zip!/innen.pdf"]})})
        return data, docs

    def not_filed(self) -> dict[str, tuple]:
        return {r[0]: r[1:] for r in self.rows("SELECT name, reason, path, attachment FROM document_not_filed")}

    def staging_gone(self) -> None:
        self.assertFalse((self.data / "inbox" / ZipStaging.NAME).exists())


class DropZoneZipTest(ZipIntakeCase):
    def test_members_are_archived_and_a_left_out_member_keeps_the_zip(self):
        data, docs = self.package()
        self.drop("Paket.zip", data)
        out = self.run_ok("dokumente", "intake")
        self.assertEqual(sorted(self.api_names()), ["a.pdf", "innen.pdf", "r.xlsx"])
        self.assertEqual(self.indexed(), sorted(self.sha(d) for d in docs.values()))
        for member, content in docs.items():
            [origin] = self.sidecar(self.sha(content)).header.herkunft
            self.assertEqual((origin.art, origin.pfad), ("eingang", f"Paket.zip!/{member}"))
        self.assertEqual(sorted(r[0] for r in self.rows("SELECT path FROM document_origin")),
                         sorted(f"Paket.zip!/{m}" for m in docs))
        self.assertEqual(self.not_filed()["tool.py"][0], "keine_unterlage")
        self.assertTrue((self.zone / "Paket.zip").is_file(), "tool.py lives only in the archive")
        self.assertIn("Paket.zip: bleibt liegen - 1 Datei(en) darin nicht abgelegt", out)
        self.assertIn("inbox/dokumente/Paket.zip!/Belege/a.pdf", out)
        self.assertIn("aus ZIP-Archiven: 1 Datei(en) bewusst ausgelassen, 0 nicht aufgenommen", out)
        self.staging_gone()

        out = self.run_ok("dokumente", "intake")         # the next run: all known, nothing sent, still kept
        self.assertEqual(len(self.api.requests), 3)
        self.assertTrue((self.zone / "Paket.zip").is_file())
        self.assertIn("bleibt liegen", out)
        self.staging_gone()

    def test_zip_of_documents_only_leaves_the_drop_zone(self):
        self.drop("Belege.zip", zip_of({"a.pdf": self.pdf_bytes("Erfundene Quittung 3"), ".DS_Store": b"x"}))
        out = self.run_ok("dokumente", "intake")
        self.assertEqual(self.api_names(), ["a.pdf"])
        self.assertFalse((self.zone / "Belege.zip").exists())
        self.assertIn("Belege.zip: entpackt", out)
        self.staging_gone()

    def test_bank_folder_inside_the_zip(self):
        self.drop("Unterlagen 2026.zip", zip_of({"bankenscheiße/2026-01.pdf": self.pdf_bytes("Erfundene Seite"),
                                                 "rechnung.pdf": self.pdf_bytes("Erfundene Rechnung 9")}))
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), ["rechnung.pdf"])
        self.assertEqual(self.not_filed()["2026-01.pdf"][0], "bankunterlage")
        self.assertTrue((self.zone / "Unterlagen 2026.zip").is_file())

    def test_a_member_that_fails_keeps_the_zip(self):
        self.drop("Gemischt.zip", zip_of({"a.pdf": self.pdf_bytes("Erfundene Quittung"), "b.rtf": b"{\\rtf1 x}"}))
        out, _ = self.run_fails("dokumente", "intake")
        self.assertIn("inbox/dokumente/Gemischt.zip!/b.rtf", out)
        self.assertEqual(self.api_names(), ["a.pdf"])
        self.assertTrue((self.zone / "Gemischt.zip").is_file())
        self.assertEqual(self.not_filed()["b.rtf"][:2], ("dateityp", "Gemischt.zip!/b.rtf"))
        self.staging_gone()

    def test_a_member_differing_only_in_case_keeps_its_row_when_its_namesake_got_in(self):
        self.drop("Doppelt.zip", zip_of({"Rechnung.pdf": self.pdf_bytes("Erfundene Rechnung 5"),
                                         "rechnung.pdf": b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog"}))
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), ["Rechnung.pdf"])
        self.assertEqual(self.not_filed()["rechnung.pdf"][:2], ("nicht_lesbar", "Doppelt.zip!/rechnung.pdf"))
        self.assertTrue((self.zone / "Doppelt.zip").is_file())

    def test_over_a_limit_is_one_failed_entry_and_the_zip_stays(self):
        data, _ = self.package()
        self.drop("Gross.zip", data)
        with mock.patch.object(ZipLimits, "MAX_MEMBERS", 2):
            out, _ = self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), [])
        self.assertEqual(self.not_filed(), {"Gross.zip": ("zu_gross", "Gross.zip", "")})
        self.assertTrue((self.zone / "Gross.zip").is_file())
        self.assertIn("mehr als 2", out)
        self.staging_gone()


class BankZipTest(ZipIntakeCase):
    def test_harmless_pdf_in_a_statement_named_zip_is_refused(self):
        self.drop("Kontoauszuege.zip", zip_of({"brief.pdf": self.pdf_bytes("Erfundener Brief ohne Konto")}))
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), [])
        self.assertEqual(self.not_filed()["brief.pdf"][0], "bankunterlage")
        self.assertTrue((self.zone / "Kontoauszuege.zip").is_file())

    def test_bank_export_in_a_neutral_zip_is_refused(self):
        export = self.export_csv(self.tmp / "werkstatt" / "umsaetze.csv").read_bytes()
        self.drop("Paket.zip", zip_of({"daten.csv": export, "a.pdf": self.pdf_bytes("Erfundene Rechnung 7")}))
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.api_names(), ["a.pdf"])
        self.assertEqual(self.not_filed()["daten.csv"][0], "bankunterlage")
        self.assertTrue((self.zone / "Paket.zip").is_file())


class MixedBankFolderTypesTest(ZipIntakeCase):
    """the two rules meet: in a mixed bank folder ([ordner] bankunterlagen_gemischt, '*kontoausz*' in the
    committed rules) only a checkable text PDF goes on - a spreadsheet, a csv and a zip are refused before
    anything is read or sent, and so is every member below such a folder inside a zip (a PDF too); the same
    files elsewhere go the normal way of their type"""
    CSV = "Posten;Menge;Preis\r\nErfundene Beratung;2;120\r\nErfundene Fahrt;1;35\r\n"

    def files(self, folder: Path) -> dict[str, bytes]:
        work = self.tmp / "werkstatt"
        files = {"rechnung.xlsx": xlsx(work / "rechnung.xlsx", INVOICE_ROWS).read_bytes(),
                 "liste.csv": self.CSV.encode("utf-8"),
                 "Paket.zip": zip_of({"a.pdf": self.pdf_bytes("Erfundene Rechnung 5", "Betrag 9,00 EUR")})}
        for name, data in files.items():
            self.put(folder / name, data)
        return files

    def test_tables_and_zips_are_refused_in_a_mixed_bank_folder_and_go_their_way_elsewhere(self):
        mixed = self.outside / "Kontoauszuege erfunden"
        self.files(mixed)
        self.pdf(mixed / "brief.pdf", "Erfundene Bank AG", "Sehr geehrter Gunnar, Ihr Termin am 01.12.2026.")
        code, out, _ = self.cli("dokumente", "intake", "--dry-run", "--json", str(mixed))
        data = json.loads(out)
        refused = {Path(f["quelle"]).name: f["kontoauszug_abgelehnt"] for f in data["dateien"]}
        self.assertEqual(refused, {"rechnung.xlsx": True, "liste.csv": True, "Paket.zip": True, "brief.pdf": False},
                         out)
        self.assertEqual([Path(s).name for s in data["aus_gemischtem_bankordner"]], ["brief.pdf"])
        out, _ = self.run_fails("dokumente", "intake", str(mixed))
        self.assertIn("liegt im gemischten Bankordner '*kontoausz*'", out)
        self.assertEqual(self.api_names(), ["brief.pdf"], "only the checked text PDF is sent")
        reasons = self.not_filed()
        self.assertEqual({n: reasons[n][0] for n in ("rechnung.xlsx", "liste.csv", "Paket.zip")},
                         dict.fromkeys(("rechnung.xlsx", "liste.csv", "Paket.zip"), "bankunterlage"))
        self.staging_gone()

        other = self.outside / "Rechnungen"
        self.files(other)
        self.put(other / "Alt.zip", zip_of({"Kontoauszuege 2026/b.pdf": self.pdf_bytes("Erfundener Bankbrief"),
                                            "c.pdf": self.pdf_bytes("Erfundene Quittung 6")}))
        out, _ = self.run_fails("dokumente", "intake", str(other))     # only b.pdf of Alt.zip fails
        self.assertEqual(sorted(self.api_names()), ["a.pdf", "brief.pdf", "c.pdf", "liste.csv", "rechnung.xlsx"])
        reason, path, _ = self.not_filed()["b.pdf"]
        self.assertEqual(reason, "bankunterlage")
        self.assertTrue(path.endswith("Alt.zip!/Kontoauszuege 2026/b.pdf"), path)
        self.assertIn("unter dem gemischten Bankordner '*kontoausz*'", out)
        self.staging_gone()


class MailZipTest(MailsCase):
    def test_zip_attachment_members_are_archived_with_the_mail_as_provenance(self):
        inner = self.pdf_bytes("innen.pdf", "Erfundene Rechnung im Archiv")
        self.index(self.mail("z1@example.de", "Ihre Rechnung 2026", "Beispiel Shop <rechnung@shop.beispiel.example>",
                             [self.attachment("Belege.zip", zip_of({"Belege/r.pdf": inner, "AGB.pdf": inner + b" "}),
                                              "application/zip")]))
        data = self.mails_json()
        self.assertEqual([f["status"] for f in data["dateien"]], ["gespeichert", "ausgelassen"])
        self.assertTrue(data["dateien"][0]["quelle"].endswith("Belege.zip!/Belege/r.pdf"))
        [origin] = self.sidecar(self.sha(inner)).header.herkunft
        self.assertEqual((origin.art, origin.anhang, origin.message_id), ("mail", "Belege.zip!/Belege/r.pdf",
                                                                          "z1@example.de"))
        self.assertEqual(self.rows("SELECT reason, attachment FROM document_not_filed"),
                         [("beipack", "Belege.zip!/AGB.pdf")])
        self.assert_no_staging()
        self.assertFalse((self.data / "inbox" / ZipStaging.NAME).exists())


class LocalAndPreviewTest(ZipIntakeCase):
    def test_local_zip_members_never_reach_the_api(self):
        data, docs = self.package()
        self.drop("Paket.zip", data, local=True)
        self.drop("Auch.zip", data)
        self.run_ok("dokumente", "intake", "--lokal")
        self.assertEqual(self.api_names(), [])
        self.assertEqual(len(self.indexed()), 3)
        self.assertTrue((self.local_zone / "Paket.zip").exists(), "tool.py keeps it")
        self.staging_gone()

    def test_preview_stores_and_sends_nothing_and_lists_the_members(self):
        data, _ = self.package()
        self.drop("Paket.zip", data)
        before = self.tree()
        code, out, err = self.cli("dokumente", "intake", "--dry-run", "--json")
        self.assertEqual(code, 0, out + err)
        report = json.loads(out)
        files = {f["quelle"]: f for f in report["dateien"]}
        for member in ("Belege/a.pdf", "r.xlsx", "alt.zip!/innen.pdf"):
            entry = files[f"inbox/dokumente/Paket.zip!/{member}"]
            self.assertEqual(entry["vorschau"], "neu")
            self.assertIsNotNone(entry["geschaetzt_usd"])
        self.assertEqual(self.api_names(), [])
        self.assertEqual(self.indexed(), [])
        self.assertEqual(self.tree(), before)
        self.staging_gone()
