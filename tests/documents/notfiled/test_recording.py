"""Nothing may get lost unseen: every run records on the list 'nicht aufgenommen' what it did not
archive - folder walks (other types one by one, an excluded folder once, boilerplate, bank refusals),
mail runs (images, other types, excluded senders, boilerplate - with the mail's provenance) and its
own failures; an entry disappears once a later run archives that source; a preview records only what
is certain, says so and changes nothing else; an aborted run still records; tries count real runs.
Invented data only."""
import io
import json
from unittest import mock

from documents.intake.intake_case import IntakeCase
from documents.intake.test_source_location import junction
from documents.mailsource.mails_case import MailsCase
from papierkram.documents.intake.folder_walk import FolderWalk
from papierkram.documents.intake.intake_scheduler import IntakeScheduler
from papierkram.documents.transcription.errors import ApiAuthenticationError, ApiCallError

SHOP = "Beispiel Shop <rechnung@shop.beispiel.example>"
OTHER = "Werbung <news@werbung.example>"


class ListCase(IntakeCase):
    def entries(self) -> dict[str, tuple]:
        """name -> (kind, reason, file_type, tries)"""
        return {r[0]: tuple(r[1:]) for r in self.rows(
            "SELECT name, kind, reason, file_type, tries FROM document_not_filed ORDER BY name")}

    COLUMNS = ("source_key", "sha256", "size_bytes", "reason_text", "origin_kind", "message_key", "mail_id",
               "attachment", "path")

    def row(self, name: str) -> dict:
        rows = self.rows(f"SELECT {', '.join(self.COLUMNS)} FROM document_not_filed WHERE name = ?", (name,))
        self.assertEqual(len(rows), 1, name)
        return dict(zip(self.COLUMNS, rows[0]))


class FolderRunTest(ListCase):
    def setUp(self):
        super().setUp()
        root = self.folder = self.outside / "unterlagen"
        self.pdf(root / "brief.pdf", "Erfundener Brief an Gunnar")
        self.put(root / "tabelle.rtf", b"erfundene Tabelle")      # a type that is not supported
        self.put(root / "sub" / "notiz.docx", b"PK erfunden")
        for n in range(3):
            self.put(root / ".venv" / "lib" / f"m{n}.py", "x = 1\n")
        self.pdf(root / "AGB.pdf", "Allgemeine Geschäftsbedingungen erfunden")
        self.pdf(root / "bankenscheiße" / "auszug.pdf", "Erfundener Auszug")

    def test_a_folder_run_lists_every_left_out_file_one_by_one(self):
        out, _ = self.run_fails("dokumente", "intake", str(self.folder))      # the bank file fails
        self.assertEqual(self.entries(), {
            ".venv": ("ausgelassen", "ordnermuster", "ordner", 1),
            "AGB.pdf": ("ausgelassen", "beipack", ".pdf", 1),
            "auszug.pdf": ("gescheitert", "bankunterlage", ".pdf", 1),
            "notiz.docx": ("gescheitert", "nicht_lesbar", ".docx", 1),      # read locally: broken
            "tabelle.rtf": ("gescheitert", "dateityp", ".rtf", 1)})
        venv, sheet = self.row(".venv"), self.row("tabelle.rtf")
        self.assertIn("3 Datei(en)", venv["reason_text"])
        self.assertEqual((sheet["origin_kind"], sheet["path"]), ("datei", str(self.folder / "tabelle.rtf")))
        self.assertEqual(sheet["sha256"], self.sha(self.folder / "tabelle.rtf"), "other types are hashed")
        self.assertEqual(self.row("AGB.pdf")["sha256"], "", "a left-out file is not read")
        self.assertEqual(len(self.indexed()), 1, "brief.pdf is archived and not on the list")
        self.assertIn("Nicht aufgenommen: 3 gescheitert, 2 ausgelassen - zeigen mit "
                      "'papierkram dokumente nicht-aufgenommen'.", out)
        listed = json.loads(self.run_ok("dokumente", "nicht-aufgenommen", "--json"))
        self.assertIn("tabelle.rtf", json.dumps(listed, ensure_ascii=False))

    def test_a_preview_records_only_certain_states_and_changes_nothing_else(self):
        before, rows = self.tree(), self.indexed()
        code, out, err = self.cli("dokumente", "intake", str(self.folder), "--dry-run", "--json")
        self.assertEqual(code, 1, err)          # the bank file would fail
        self.assertEqual((self.tree(), self.indexed()), (before, rows), "nothing stored, nothing moved")
        self.assertEqual(self.api.requests, [])
        entries = self.entries()
        self.assertNotIn("brief.pdf", entries, "'would be new' is no entry")
        self.assertEqual({k: v[3] for k, v in entries.items()}, dict.fromkeys(entries, 0), "a preview is no try")
        self.assertEqual(set(entries), {".venv", "AGB.pdf", "auszug.pdf", "notiz.docx", "tabelle.rtf"})
        said = json.loads(out)["nicht_aufgenommen"]
        self.assertEqual((said["aufgefrischt"], said["eintraege"], said["auf_der_liste"]),
                         (True, 5, {"gescheitert": 3, "ausgelassen": 2}))
        self.run_fails("dokumente", "intake", str(self.folder))
        self.assertEqual({k: v[3] for k, v in self.entries().items()}["tabelle.rtf"], 1, "tries count real runs")


class FailureTest(ListCase):
    def test_a_failed_file_leaves_the_list_once_a_later_run_archives_it(self):
        self.drop("brief.txt", "Erfundener Brief.\n")
        self.api.results["brief.txt"] = ApiCallError("brief.txt: Server antwortet nicht", status=500)
        self.run_fails("dokumente", "intake")
        self.assertEqual(self.entries(), {"brief.txt": ("gescheitert", "fehler", ".txt", 1)})
        del self.api.results["brief.txt"]
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.entries(), {})

    def test_a_stopped_run_lists_the_files_it_never_tried(self):
        for name in ("a.txt", "b.txt"):
            self.drop(name, f"Brief {name}.\n")
        self.api.results["a.txt"] = ApiAuthenticationError("a.txt: Schlüssel abgelehnt", status=401)
        self.run_fails("dokumente", "intake", "--parallel", "1")
        self.assertEqual(self.entries(), {"a.txt": ("gescheitert", "fehler", ".txt", 1),
                                          "b.txt": ("gescheitert", "nicht_versucht", ".txt", 1)})

    def test_a_run_that_crashes_still_records(self):
        self.drop("a.txt", "Brief A.\n")
        with mock.patch.object(IntakeScheduler, "run", side_effect=RuntimeError("erfundener Absturz")), \
                self.assertRaises(RuntimeError):
            self.cli("dokumente", "intake")
        self.assertEqual(self.entries(), {"a.txt": ("gescheitert", "nicht_versucht", ".txt", 1)})
        self.assertTrue((self.zone / "a.txt").exists())


class PassedOverTest(ListCase):
    """what a run passes over before the intake is listed too: ignored names in the drop zone, what the
    takeover does not take, links a folder walk does not follow - and a refused path stops before any walk"""
    LEFT_OUT = ("ausgelassen", "ordnermuster")

    def test_ignored_names_in_the_drop_zone_are_listed_helper_files_stay_silent(self):
        self.drop(".Rechnung.pdf", b"%PDF erfunden")
        self.drop("temp_scan.pdf", b"%PDF erfunden", local=True)
        self.drop("desktop.ini", "[erfunden]\n")
        self.run_ok("dokumente", "intake")
        self.assertEqual(self.entries(), {".Rechnung.pdf": (*self.LEFT_OUT, ".pdf", 1),
                                          "temp_scan.pdf": (*self.LEFT_OUT, ".pdf", 1)})

    def test_the_takeover_lists_what_it_passes_over(self):
        docs = self.akten / "versicherung" / "beispiel_kfz" / "dokumente"
        self.put(docs / "2022-03-20_police_schein.txt", "Erfundene Police.\n")
        self.put(docs / ".versteckt.pdf", b"%PDF erfunden")                     # (a) ignored name
        self.put(docs / ".gitkeep", "")                                         # helper file: silent
        self.put(docs / "alt" / "brief.txt", "Erfundener Brief.\n")              # (b) sub-folder
        self.put(self.akten / "versicherung" / "Falscher Name" / "dokumente" / "x.txt", "Erfunden.\n")   # (c)
        self.put(self.akten / "versicherung" / "lose.pdf", b"%PDF erfunden")    # (d) directly in the area
        self.put(docs.parent / "scan.pdf", b"%PDF erfunden")                    # (d) beside dokumente/
        self.put(docs.parent / "notizen.md", "# Erfundene Notizen\n")           # a note: belongs there
        self.run_ok("dokumente", "uebernehmen", "--dry-run")
        self.assertEqual(self.entries(), {".versteckt.pdf": (*self.LEFT_OUT, ".pdf", 0),
                                          "alt": (*self.LEFT_OUT, "ordner", 0),
                                          "dokumente": (*self.LEFT_OUT, "ordner", 0),
                                          "lose.pdf": (*self.LEFT_OUT, ".pdf", 0),
                                          "scan.pdf": (*self.LEFT_OUT, ".pdf", 0)})

    def test_a_link_the_folder_walk_does_not_follow_is_listed(self):
        self.put(self.tmp / "anderswo" / "fremd.txt", "Erfundenes Fremdes.\n")
        if not junction(self.outside / "verknuepft", self.tmp / "anderswo"):
            self.skipTest("no junction on this system")
        self.run_ok("dokumente", "intake", str(self.outside))
        self.assertEqual(self.entries(), {"verknuepft": (*self.LEFT_OUT, "ordner", 1)})
        self.assertIn("Verknüpfung nicht verfolgt", self.row("verknuepft")["reason_text"])

    def test_a_refused_path_stops_before_the_first_folder_is_walked(self):
        self.put(self.outside / "brief.txt", "Erfundener Brief.\n")
        (self.data / "bank").mkdir(exist_ok=True)
        with mock.patch.object(FolderWalk, "run", autospec=True) as walk:
            out, err = self.run_fails("dokumente", "intake", str(self.outside), str(self.data / "bank"))
        self.assertIn("als Ordner nicht einlesbar", out + err)
        walk.assert_not_called()


class MailRunTest(MailsCase, ListCase):
    def setUp(self):
        super().setUp()
        from PIL import Image          # a real PNG: it can be archived with --bilder
        png = io.BytesIO()
        Image.new("RGB", (40, 40), (200, 10, 10)).save(png, "PNG")
        self.index(
            self.mail("m1@example.de", "Ihre Rechnung 2026", SHOP,
                      [self.attachment("Rechnung.pdf", self.pdf_bytes("r.pdf")),
                       self.attachment("vertrag.rtf", b"{\\rtf1 erfunden}", "application/rtf"),   # not supported
                       self.attachment("scan.png", png.getvalue(), "image/png"),
                       self.attachment("AGB.pdf", self.pdf_bytes("agb.pdf", "AGB erfunden"))]),
            self.mail("m2@example.de", "Ihre Rechnung Werbung", OTHER,
                      [self.attachment("Angebot.pdf", self.pdf_bytes("w.pdf"))]))

    def test_left_out_attachments_are_listed_with_their_mail(self):
        self.mails_json("--alle-mails", "--ohne-absender", "werbung.example")
        self.assertEqual(self.entries(), {
            "AGB.pdf": ("ausgelassen", "beipack", ".pdf", 1),
            "Angebot.pdf": ("ausgelassen", "absender", ".pdf", 1),
            "scan.png": ("ausgelassen", "bild", ".png", 1),
            "vertrag.rtf": ("gescheitert", "dateityp", ".rtf", 1)})
        scan = self.row("scan.png")
        self.assertEqual((scan["origin_kind"], scan["message_key"], scan["attachment"], scan["sha256"]),
                         ("mail", "m1@example.de", "scan.png", ""))
        self.assertEqual(scan["mail_id"], self.mail_id("m1@example.de"))
        self.assertEqual(scan["source_key"], "mail:m1@example.de:scan.png")
        self.assertGreater(scan["size_bytes"], 0)

    def test_an_image_left_out_disappears_after_a_run_with_images(self):
        self.mails_json("--alle-mails", "--ohne-absender", "werbung.example")
        self.assertIn("scan.png", self.entries())
        self.mails_json("--alle-mails", "--ohne-absender", "werbung.example", "--bilder", "--bild-min-kb", "0")
        self.assertNotIn("scan.png", self.entries())
        self.assertIn("vertrag.rtf", self.entries())
