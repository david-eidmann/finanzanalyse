"""B2 of the review: a link never hides a deadline, a 'Handlungsbedarf' or an open payment. A link is a
pointer only; fristen, liste --offen, search and Akten compute the paper from all its files; a tick on
one file never closes another file's entry; 'trennen' restores the previous state exactly."""
import datetime as dt
import json

from finanzanalyse.documents.akte_documents import AkteDocuments
from documents.versions.versions_case import VersionsCase

TODAY = "2026-11-29"


class PaperViewTest(VersionsCase):
    def link(self, digital, scan):
        links, _ = self.linker().link(digital.sha256[:8], scan.sha256[:8])
        self.assertEqual(len(links), 1)

    def fristen(self, *extra):
        return [(e["id"], e["art"], e["datum"], e["status"])
                for e in self.run_json("fristen", "--stichtag", TODAY, *extra)]

    def test_the_earlier_open_frist_of_the_version_is_shown(self):
        digital, scan = self.digital_and_scan(dict(frist=dt.date(2026, 12, 20)), frist=dt.date(2026, 12, 5))
        self.link(digital, scan)
        self.assertEqual(self.fristen(), [(scan.sha256, "frist", "2026-12-05", "offen")])
        self.finanz("dokumente", "tag", "add", scan.sha256[:8], "erledigt")
        self.assertEqual(self.fristen(), [(digital.sha256, "frist", "2026-12-20", "offen")],
                         "ticking off the version's frist leaves the main's own frist open")

    def test_main_erledigt_never_closes_the_version_s_open_frist(self):
        digital, scan = self.digital_and_scan(dict(frist=dt.date(2026, 12, 20), tags=("erledigt",)),
                                              frist=dt.date(2026, 12, 20))
        self.link(digital, scan)
        self.assertEqual(self.fristen(), [(scan.sha256, "frist", "2026-12-20", "offen")])
        self.assertEqual([d["id"] for d in self.run_json("liste", "--offen")], [digital.sha256])

    def test_bezahlt_on_the_version_never_pays_the_main(self):
        digital, scan = self.digital_and_scan(dict(faellig=dt.date(2026, 12, 20), tags=("ausstehend",)),
                                              faellig=dt.date(2026, 12, 20), tags=("bezahlt",))
        self.link(digital, scan)
        self.assertEqual(self.fristen(), [(digital.sha256, "faellig", "2026-12-20", "offen")])
        self.assertEqual(len(self.run_json("liste", "--offen")), 1)
        self.assertNotIn("bezahlt", self.doc(digital).tag_keys)

    def test_a_frist_written_into_the_version_after_the_link_is_shown(self):
        digital, scan = self.digital_and_scan()
        self.link(digital, scan)
        stored = self.store.open(scan.index_path)
        self.store.rewrite(stored, stored.header.replace(frist=dt.date(2026, 12, 1), handlungsbedarf="Widerspruch"))
        self.assertEqual(self.fristen(), [(scan.sha256, "frist", "2026-12-01", "offen")])

    def test_tags_and_akten_of_any_file_find_the_paper_once(self):
        digital, scan = self.digital_and_scan(dict(tags=("rechnung",)), tags=("strom",), akten=("haus/beispiel_strom",))
        self.link(digital, scan)
        for argv in (("liste", "--tag", "strom"), ("liste", "--akte", "haus/beispiel_strom"),
                     ("liste", "--tag", "strom", "--tag", "rechnung")):
            self.assertEqual([d["id"] for d in self.run_json(*argv)], [digital.sha256], argv)
        hits = self.run_json("suche", "--tag", "strom")["treffer"]
        self.assertEqual([h["id"] for h in hits], [digital.sha256])
        self.assertEqual(self.run_json("liste")[0]["papier_tags"], ["rechnung", "strom"])
        akte = AkteDocuments.of(AkteDocuments.by_akte(self.db), "haus/beispiel_strom")
        self.assertEqual([d.sha256 for d in akte.documents], [digital.sha256])
        self.assertEqual([d.sha256 for d in akte.tagged("rechnung")], [digital.sha256])
        self.assertEqual([d["id"] for d in self.run_json("liste", "--tag", "strom", "--mit-fassungen")],
                         [scan.sha256], "--mit-fassungen filters each file on its own")

    def test_trennen_restores_both_sidecars_exactly(self):
        digital, scan = self.digital_and_scan(dict(frist=dt.date(2026, 12, 20), tags=("rechnung",)),
                                              frist=dt.date(2026, 12, 5), tags=("bezahlt",), akten=("haus/x",))
        before = {p: p.read_text(encoding="utf-8") for p in (digital.sidecar_path, scan.sidecar_path)}
        listed_before = sorted(self.fristen("--alle"))
        self.link(digital, scan)
        self.linker().separate(scan.sha256[:8], digital.sha256[:8])
        self.assertEqual(digital.sidecar_path.read_text(encoding="utf-8"), before[digital.sidecar_path])
        added = [l for l in scan.sidecar_path.read_text(encoding="utf-8").splitlines()
                 if l not in before[scan.sidecar_path].splitlines()]
        self.assertEqual(added, [f'nicht_fassung_von = ["{digital.sha256}"]'])
        self.assertEqual(sorted(self.fristen("--alle")), listed_before)
        self.assertEqual(json.dumps(self.run_json("liste")[0]["tags"]), json.dumps(["rechnung"]))
