"""TagService on the sidecars (add/remove/rename = merge) and tag filters with 'umfasst'."""
import hashlib
from collections import Counter

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.sidecar_error import SidecarError
from finanzanalyse.documents.archive.tag_catalog import TagCatalog
from finanzanalyse.documents.archive.tag_filter import TagFilter
from finanzanalyse.documents.archive.tag_error import TagError
from finanzanalyse.documents.archive.tag_service import TagService

CATALOG = TagCatalog.from_data({"tag": [
    {"name": "arbeit", "beschreibung": "Berufliches", "umfasst": ["gärtnerei", "firma"]},
    {"name": "gärtnerei", "beschreibung": "eigener Betrieb", "umfasst": ["pflanzen"]},
    {"name": "pflanzen", "beschreibung": "Pflanzeneinkauf"},
    {"name": "firma", "beschreibung": "Arbeitgeber"},
    {"name": "rechnung", "beschreibung": "Rechnung", "verwandt": ["mahnung"]},
    {"name": "mahnung", "beschreibung": "Mahnung"},
    {"name": "erledigt", "beschreibung": "abgehakt"},
]})


def content(n: int) -> bytes:
    return f"%PDF-1.4 erfundenes Dokument {n}".encode()


class TagServiceTest(ArchiveCase):
    def service(self, spellings=None) -> TagService:
        return TagService(self.store, CATALOG, spellings)

    def stamped_put(self, n: int, tags):
        """a document whose tags are model-owned (fingerprints taken right after 'transcription')"""
        doc = self.put(content(n), slug=f"beispiel-{n}", tags=tuple(tags))
        Sidecar(doc.header, doc.text).stamped().write(doc.sidecar_path)
        return self.store.open(doc.index_path)

    def test_state_tags_are_never_renamed(self):
        doc = self.stamped_put(1, ["erledigt"])
        before = doc.sidecar_path.read_bytes()
        for old, new in (("erledigt", "fertig"), ("Erledigt", "x"), ("offen", "bezahlt")):
            with self.assertRaises(TagError):
                self.service(Counter()).rename(old, new)
        self.assertEqual(doc.sidecar_path.read_bytes(), before)
        self.assertEqual(self.service(Counter()).rename("Erledigt", "erledigt").changed, [])

    def test_add_writes_display_form_and_skips_present(self):
        doc = self.stamped_put(1, ["rechnung"])
        self.assertIn("tags", Sidecar.read(doc.sidecar_path).model_owned_fields())
        change = self.service(Counter()).add(doc.index_path, ["Gaertnerei", "RECHNUNG", "Erledigt"])
        self.assertEqual((change.changed, change.unchanged), (["gärtnerei", "erledigt"], ["RECHNUNG"]))
        after = Sidecar.read(doc.sidecar_path)
        self.assertEqual(after.header.tags, ("rechnung", "gärtnerei", "erledigt"))
        self.assertNotIn("tags", after.model_owned_fields(), "tag add counts as a hand change")
        self.assertIn("titel", after.model_owned_fields(), "other fields stay model-owned")
        self.assertEqual(after.header.transkription.stand, doc.header.transkription.stand)

    def test_unknown_tag_gets_the_most_used_spelling(self):
        doc = self.put(content(1))
        spellings = {"heizoel": Counter({"Heizöl": 3, "heizoel": 1})}
        self.assertEqual(self.service(spellings).add(doc.index_path, ["HEIZOEL"]).changed, ["Heizöl"])
        tie = {"holz": Counter({"Holz": 2, "holz": 2})}
        self.assertEqual(self.service(tie).add(doc.index_path, ["HOLZ"]).changed, ["Holz"])
        self.assertEqual(self.service().add(doc.index_path, ["  Neues Ding "]).changed, ["neues ding"])

    def test_remove_by_key(self):
        doc = self.put(content(1), tags=("Gärtnerei", "rechnung"))
        change = self.service().remove(doc.index_path, ["gaertnerei", "mahnung"])
        self.assertEqual((change.changed, change.unchanged), (["Gärtnerei"], ["mahnung"]))
        self.assertEqual(Sidecar.read(doc.sidecar_path).header.tags, ("rechnung",))
        unchanged = doc.sidecar_path.read_bytes()
        self.service().remove(doc.index_path, ["mahnung"])
        self.assertEqual(doc.sidecar_path.read_bytes(), unchanged, "nothing to remove: not rewritten")

    def test_broken_sidecar_is_never_rewritten(self):
        doc = self.put(content(1))
        doc.sidecar_path.write_bytes(b"+++\nkaputt\n")
        with self.assertRaises(SidecarError):
            self.service().add(doc.index_path, ["rechnung"])
        self.assertEqual(doc.sidecar_path.read_bytes(), b"+++\nkaputt\n")

    def test_rename_merges_across_all_sidecars(self):
        one = self.stamped_put(1, ["Gärtnerei", "rechnung"])
        two = self.put(content(2), slug="beispiel-2", tags=("gaertnerei", "pflanze", "gärtnerei"))
        three = self.put(content(3), slug="beispiel-3", tags=("rechnung",))
        broken = self.put(content(4), slug="beispiel-4", tags=("pflanze",))
        broken.sidecar_path.write_bytes(b"+++\nkaputt\n")
        untouched = three.sidecar_path.read_bytes()
        change = self.service().rename("Pflanze", "Pflanzen")
        self.assertEqual(change.display, "pflanzen")
        self.assertEqual(change.changed, [two.index_path])
        self.assertEqual([p.path for p in change.skipped], [broken.index_path.replace(".pdf", ".md")])
        change = self.service().rename("gärtnerei", "Gaertnerei")
        self.assertEqual(change.display, "gärtnerei", "the catalogue name wins")
        self.assertEqual(sorted(change.changed), sorted([one.index_path, two.index_path]))
        self.assertEqual(Sidecar.read(one.sidecar_path).header.tags, ("gärtnerei", "rechnung"))
        self.assertEqual(Sidecar.read(two.sidecar_path).header.tags, ("gärtnerei", "pflanzen"))
        self.assertEqual(three.sidecar_path.read_bytes(), untouched)
        self.assertEqual(broken.sidecar_path.read_bytes(), b"+++\nkaputt\n")
        after = Sidecar.read(one.sidecar_path)
        self.assertEqual(after.header.transkription.stand, one.header.transkription.stand)
        self.assertNotIn("tags", after.model_owned_fields())
        self.assertEqual([p.name for p in self.ctx.data_dir.documents.rglob("temp_*")], [])
        # merge into an existing other key: both become one tag
        self.service().rename("rechnung", "gärtnerei")
        self.assertEqual(Sidecar.read(one.sidecar_path).header.tags, ("gärtnerei",))
        self.assertEqual(Sidecar.read(three.sidecar_path).header.tags, ("gärtnerei",))


class TagFilterTest(ArchiveCase):
    def test_umfasst_is_transitive_in_filters(self):
        self.put(content(1), slug="a", tags=("Pflanzen",))
        self.put(content(2), slug="b", tags=("firma",))
        self.put(content(3), slug="c", tags=("rechnung",))
        self.index().refresh(quiet=True)
        titles = lambda tags: sorted(d.tag_keys[0] for d in self.repo.with_tags(TagFilter(CATALOG, tags).groups()))
        self.assertEqual(titles(["arbeit"]), ["firma", "pflanzen"])
        self.assertEqual(titles(["Gärtnerei"]), ["pflanzen"])
        self.assertEqual(titles(["arbeit", "rechnung"]), [])
        self.assertEqual(titles([]), ["firma", "pflanzen", "rechnung"])
        self.assertEqual(TagFilter(CATALOG, ["arbeit"]).notes(), ["arbeit (mit gärtnerei, pflanzen, firma)"])
        self.assertEqual(TagFilter(CATALOG, ["rechnung"]).widened(), [frozenset({"rechnung", "mahnung"})])
