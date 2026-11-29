"""Sidecar writes never leave an unreadable file (escapes, read-back before the rename, nothing copied
when the header cannot be written) and keep Gunnar's '#' comments. Invented data only."""
from unittest import mock

from documents.archive.archive_case import ArchiveCase
from documents.archive.test_tag_service import CATALOG, content
from finanzanalyse.core.errors import TomlValueError
from finanzanalyse.documents.archive.sidecar import Sidecar
from finanzanalyse.documents.archive.sidecar_error import SidecarError
from finanzanalyse.documents.archive.tag_service import TagService


class SidecarWriteSafetyTest(ArchiveCase):
    def test_control_characters_and_del_round_trip(self):
        doc = self.put(content(1))
        title = "Titel\x7fmit\x00Steuer\x1bzeichen\tund Tab"
        again = self.store.rewrite(doc, doc.header.replace(titel=title, tags=("a\x7fb",)))
        self.assertEqual(Sidecar.read(again.sidecar_path).header.titel, title)

    def test_unwritable_text_leaves_the_old_sidecar(self):
        doc = self.put(content(1))
        before = doc.sidecar_path.read_bytes()
        with self.assertRaises(TomlValueError):
            self.store.rewrite(doc, doc.header.replace(titel="kaputt \udc80"))
        self.assertEqual(doc.sidecar_path.read_bytes(), before)

    def test_unreadable_render_is_never_renamed_onto_the_sidecar(self):
        doc = self.put(content(1))
        before = doc.sidecar_path.read_bytes()
        with mock.patch.object(Sidecar, "render", return_value="+++\nid = 1\n+++\n\n"), \
                self.assertRaises(SidecarError):
            self.store.rewrite(doc, doc.header.replace(titel="neu"))
        self.assertEqual(doc.sidecar_path.read_bytes(), before)
        self.assertEqual([p.name for p in doc.sidecar_path.parent.iterdir() if p.name.startswith("temp_")], [])

    def test_add_with_unwritable_header_copies_nothing(self):
        with self.assertRaises(TomlValueError):
            self.put(content(2), titel="\ud800")
        with self.assertRaises(SidecarError):
            self.put(content(3), text="Abschrift \ud83d ohne Paar")
        self.assertFalse(any(p.is_file() for p in self.ctx.data_dir.documents.rglob("*")))


class SidecarCommentTest(ArchiveCase):
    def test_hand_comments_survive_a_program_write(self):
        doc = self.put(content(1), tags=("haus",))
        raw = doc.sidecar_path.read_text("utf-8")
        edited = raw.replace("+++\n", "+++\n# Original liegt beim Steuerberater\n", 1).replace(
            "akten = []", "akten = []  # später zuordnen")
        doc.sidecar_path.write_text(edited, "utf-8", newline="\n")
        TagService(self.store, CATALOG).add(doc.index_path, ["erledigt"])
        written = doc.sidecar_path.read_text("utf-8")
        self.assertTrue(written.startswith("+++\n# Original liegt beim Steuerberater\n# später zuordnen\nid = "),
                        written[:120])
        again = Sidecar.read(doc.sidecar_path)
        self.assertEqual(again.header.tags, ("haus", "erledigt"))
        self.assertEqual(again.render(), written, "canonical: a second write changes no byte")

    def test_unicode_line_separators_in_a_hand_comment_do_not_block_writes(self):
        doc = self.put(content(1), tags=("haus",))
        raw = doc.sidecar_path.read_text("utf-8")
        comment = "# Notiz zweite Zeile dritte\x85vierte"
        doc.sidecar_path.write_text(raw.replace("+++\n", f"+++\n{comment}\n", 1), "utf-8", newline="\n")
        TagService(self.store, CATALOG).add(doc.index_path, ["erledigt"])
        again = Sidecar.read(doc.sidecar_path)
        self.assertEqual(again.header.tags, ("haus", "erledigt"))
        self.assertEqual(again.header.kommentare, (comment,))
        self.assertEqual(again.render(), doc.sidecar_path.read_text("utf-8"))
