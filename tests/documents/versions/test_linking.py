"""'dubletten suchen' never links, it lists the certain pair with the command; linking (by hand only)
writes only fassung_von into the version's sidecar (a pointer: nothing copied, the main untouched),
flattens chains, refuses named errors; unlinking restores the exact previous sidecar; the index rebuilt
from the sidecars equals the incremental one."""
import datetime as dt

from finanzanalyse.core.file_hash import FileHash
from finanzanalyse.documents.archive.archive_index import ArchiveIndex
from finanzanalyse.documents.documents_error import DocumentsError
from finanzanalyse.documents.versions.versions_error import VersionsError
from documents.versions.versions_case import VersionsCase


class SearchListsOnlyTest(VersionsCase):
    def test_search_lists_the_certain_pair_and_links_nothing_verknuepfen_and_trennen_still_work(self):
        digital, scan = self.digital_and_scan()
        sidecars = {p: p.read_bytes() for p in (digital.sidecar_path, scan.sidecar_path)}
        report = self.linker().search()
        self.assertEqual([set(v.shas) for v in report.pending], [{digital.sha256, scan.sha256}])
        self.assertEqual({p: p.read_bytes() for p in sidecars}, sidecars, "no sidecar written")
        self.assertNotIn("fassung_von", scan.sidecar_path.read_text(encoding="utf-8"))
        self.assertEqual((self.doc(digital).version_count, self.doc(scan).is_version), (0, False))
        command = report.pending[0].commands()["verknuepfen"]
        self.assertEqual(command, f"finanz dokumente dubletten verknuepfen {digital.sha256[:8]} {scan.sha256[:8]}",
                         "the born-digital file is named as main")
        code, out, err = self.finanz(*command.split()[1:])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.doc(scan).version_of, digital.sha256, "verknuepfen links")
        code, out, err = self.finanz("dokumente", "dubletten", "trennen", scan.sha256[:8], digital.sha256[:8])
        self.assertEqual(code, 0, err)
        self.assertFalse(self.doc(scan).is_version, "trennen separates")


class HandLinkPointerTest(VersionsCase):
    def test_link_by_hand_is_a_pointer_only(self):
        digital, scan = self.digital_and_scan(tags=("rechnung", "erledigt"), akten=("haus/beispiel_strom",),
                                              frist=dt.date(2026, 10, 20), frist_text="zahlen bis 20.10.")
        originals = {p: FileHash.sha256(p) for p in (digital.original_path, scan.original_path)}
        main_sidecar = digital.sidecar_path.read_bytes()
        scan_header = self.store.open(scan.index_path).header
        links, _ = self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.assertEqual([(l.main.sha256, l.version.sha256) for l in links], [(digital.sha256, scan.sha256)])
        for path, sha in originals.items():
            self.assertEqual(FileHash.sha256(path), sha, "originals are never touched")
            self.assertTrue(path.with_suffix(".md").is_file())
        self.assertEqual(digital.sidecar_path.read_bytes(), main_sidecar, "nothing is copied into the main")
        self.assertEqual(self.store.open(scan.index_path).header, scan_header.replace(fassung_von=digital.sha256),
                         "the version's sidecar changes in fassung_von only")
        main, version = self.doc(digital), self.doc(scan)
        self.assertTrue(version.is_version)
        self.assertEqual(main.version_count, 1)
        self.assertEqual((main.tag_keys, main.akten, main.deadline), ((), (), None), "the main keeps its own fields")
        self.assertEqual(set(main.paper_tag_keys), {"rechnung", "erledigt"}, "the paper shows the union")
        self.assertEqual(main.paper_akten, ("haus/beispiel_strom",))
        self.assertEqual(self.linker().search().pending, [], "a linked pair is no longer listed")

    def test_hand_note_in_the_version_survives_and_a_changed_sidecar_is_refused(self):
        digital, scan = self.digital_and_scan()
        text = scan.sidecar_path.read_text(encoding="utf-8")
        scan.sidecar_path.write_text(text + "\nVon Hand: bitte aufheben.\n", encoding="utf-8")
        self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.assertIn("Von Hand: bitte aufheben.", scan.sidecar_path.read_text(encoding="utf-8"))
        self.assertEqual(self.doc(scan).version_of, digital.sha256)
        stale = self.store.open(scan.index_path)
        scan.sidecar_path.write_text(scan.sidecar_path.read_text(encoding="utf-8") + "\nNachtrag.\n", encoding="utf-8")
        with self.assertRaises(DocumentsError):
            self.store.rewrite(stale, stale.header.replace(fassung_von=""))

    def test_a_scan_main_gives_way_to_a_digital_newcomer_and_chains_are_flattened(self):
        digital, scan = self.digital_and_scan()
        third = self.store_invoice(b"%PDF third", "R-2026-1001", dt.date(2026, 10, 1),
                                   self.store.open(scan.index_path).text, sender="Beispielwerke",
                                   name="Scan_0008.pdf", eingang=dt.date(2026, 10, 9))
        links, _ = self.linker().link(scan.sha256[:8], third.sha256[:8])      # by hand: scan is main
        self.assertEqual(len(links), 1)
        self.assertEqual(self.doc(third).version_of, scan.sha256)
        self.assertTrue(self.linker().after_intake([digital.sha256]).pending, "an intake only lists")
        self.assertEqual(self.doc(scan).version_of, "")
        pair = next(v for v in self.linker().search().pending if set(v.shas) == {digital.sha256, scan.sha256})
        self.assertEqual([d.sha256 for d in pair.ordered()], [digital.sha256, scan.sha256],
                         "the born-digital file takes over from the scan main")
        links, _ = self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.assertEqual({(l.main.sha256, l.version.sha256) for l in links},
                         {(digital.sha256, scan.sha256), (digital.sha256, third.sha256)})
        for d in (scan, third):
            self.assertEqual(self.doc(d).version_of, digital.sha256, "a version never points to a version")
        self.assertEqual(self.doc(digital).version_count, 2)
        self.assertEqual(self.doc(digital).version_of, "")


class HandLinkTest(VersionsCase):
    def setUp(self):
        super().setUp()
        self.a = self.put(b"a", text="Erstes Papier.", absender="Beispiel A", name="a.pdf")
        self.b = self.put(b"b", text="Zweites Papier.", absender="Beispiel B", name="b.pdf")

    def test_named_errors(self):
        linker = self.linker()
        with self.assertRaisesRegex(VersionsError, "von sich selbst"):
            linker.link(self.a.sha256[:8], self.a.sha256[:8])
        with self.assertRaisesRegex(DocumentsError, "Kein Dokument"):
            linker.link(self.a.sha256[:8], "ffffffff")
        linker.link(self.a.sha256[:8], self.b.sha256[:8])
        with self.assertRaisesRegex(VersionsError, "Kreis"):
            self.linker().link(self.b.sha256[:8], self.a.sha256[:8])
        links, notes = self.linker().link(self.a.sha256[:8], self.b.sha256[:8])
        self.assertEqual(links, [])
        self.assertIn("schon Fassung", notes[0])

    def test_separated_pair_is_refused_unless_trotzdem(self):
        self.linker().separate(self.a.sha256[:8], self.b.sha256[:8])
        with self.assertRaisesRegex(VersionsError, "als verschieden vermerkt"):
            self.linker().link(self.a.sha256[:8], self.b.sha256[:8])
        links, _ = self.linker().link(self.a.sha256[:8], self.b.sha256[:8], force=True)
        self.assertEqual(len(links), 1)
        self.assertEqual(self.doc(self.a).not_version_of, ())
        self.assertEqual(self.doc(self.b).version_of, self.a.sha256)

    def test_link_to_a_version_goes_to_its_main(self):
        c = self.put(b"c", text="Drittes Papier.", name="c.pdf")
        self.linker().link(self.a.sha256[:8], self.b.sha256[:8])
        _, notes = self.linker().link(self.b.sha256[:8], c.sha256[:8])
        self.assertIn("selbst Fassung", notes[0])
        self.assertEqual(self.doc(c).version_of, self.a.sha256)

    def test_unlink_restores_a_standalone_document_and_remembers(self):
        before = {p: p.read_text(encoding="utf-8") for p in (self.a.sidecar_path, self.b.sidecar_path)}
        self.linker().link(self.a.sha256[:8], self.b.sha256[:8])
        result = self.linker().separate(self.b.sha256[:8], self.a.sha256[:8])
        self.assertTrue(result.unlinked)
        b = self.doc(self.b)
        self.assertEqual((b.version_of, b.is_version, b.not_version_of), ("", False, (self.a.sha256,)))
        self.assertEqual(self.doc(self.a).version_count, 0)
        self.assertEqual({d.sha256 for d in self.repo.papers()}, {self.a.sha256, self.b.sha256})
        with self.assertRaisesRegex(VersionsError, "schon als verschieden"):
            self.linker().separate(self.a.sha256[:8], self.b.sha256[:8])
        self.assertEqual(self.a.sidecar_path.read_text(encoding="utf-8"), before[self.a.sidecar_path])
        after_b = self.b.sidecar_path.read_text(encoding="utf-8")
        self.assertEqual([l for l in after_b.splitlines() if l not in before[self.b.sidecar_path].splitlines()],
                         [f'nicht_fassung_von = ["{self.a.sha256}"]'], "only Gunnar's decision is added")

    def test_two_versions_of_one_main_are_not_separated_from_each_other(self):
        c = self.put(b"c", text="Drittes Papier.", name="c.pdf")
        self.linker().link(self.a.sha256[:8], self.b.sha256[:8])
        self.linker().link(self.a.sha256[:8], c.sha256[:8])
        with self.assertRaisesRegex(VersionsError, "beide Fassungen"):
            self.linker().separate(self.b.sha256[:8], c.sha256[:8])


class SeparatedNeverAgainTest(VersionsCase):
    def test_separated_pair_is_never_proposed_again(self):
        digital, scan = self.digital_and_scan()
        self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.linker().separate(scan.sha256[:8], digital.sha256[:8])
        report = self.linker().search()
        self.assertEqual((report.pending, report.possible), ([], []))
        listing = self.linker().listing()
        self.assertEqual((listing.pending, listing.possible, listing.groups), ([], [], []))


class IndexTest(VersionsCase):
    def test_rebuild_gives_the_same_index_as_the_incremental_path(self):
        digital, scan = self.digital_and_scan(tags=("rechnung",))
        other = self.put(b"x", text="Anderes.", name="x.pdf")
        self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.linker().separate(other.sha256[:8], digital.sha256[:8])
        incremental = self.table_dump()
        papers = [(d.sha256, d.main_sha, d.version_count) for d in self.repo.all()]
        ArchiveIndex(self.ctx).rebuild()
        self.assertEqual(self.table_dump(), incremental)
        self.assertEqual([(d.sha256, d.main_sha, d.version_count) for d in self.repo.all()], papers)

    def test_fassung_von_pointing_nowhere_is_a_problem_and_shown_standalone(self):
        lost = self.put(b"lost", text="Verwaist.", fassung_von="e" * 64, name="lost.pdf")
        a = self.put(b"a", text="A.", name="a.pdf")
        chain = self.put(b"chain", text="Kette.", fassung_von=lost.sha256, name="chain.pdf")
        report = ArchiveIndex(self.ctx).rebuild()
        problems = {p.path: p.text for p in report.problems if p.kind == "fassung"}
        self.assertEqual(set(problems), {lost.index_path, chain.index_path})
        self.assertIn("kein Dokument", problems[lost.index_path])
        self.assertIn("auf eine Fassung", problems[chain.index_path])
        self.assertEqual({d.sha256 for d in self.repo.papers()}, {lost.sha256, a.sha256, chain.sha256})
