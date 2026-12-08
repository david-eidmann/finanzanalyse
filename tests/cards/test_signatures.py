"""Gunnar's signatures: only for the card with rolle 'ich', preparation (transparent, trimmed), the sheet import on an
invented sheet like the real one (scattered, long final strokes, upside down, thin blue and thick black, grey
shadows, dots), unsure instead of merged, random choice only among sure ballpoint variants, removing, pens."""
import random
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from cards.form_case import FormCase
from cards.signature_sheet_builder import SCATTERED, Scribble, SignatureSheetBuilder
from papierkram.cards.signature.contact_sheet import ContactSheet
from papierkram.cards.signature.ink_image import InkImage
from papierkram.cards.signature.page_picture import PagePicture
from papierkram.cards.signature.sheet_finding import SheetFinding
from papierkram.cards.signature.sheet_import import SheetImport
from papierkram.cards.signature.sheet_splitter import SheetSplitter
from papierkram.cards.signature.signature_chooser import SignatureChooser
from papierkram.cards.signature.signature_error import SignatureError


class SignatureStoreTest(FormCase):
    def setUp(self):
        super().setUp()
        self.family()
        self.me = self.store.get("ich")

    def test_only_the_own_card(self):
        cut = InkImage(SignatureSheetBuilder().single()).cutout()
        for other in (self.store.get("mutter"), self.store.get("giro")):
            with self.subTest(card=other.key), self.assertRaises(SignatureError):
                self.signatures.add(other, cut, "kuli", "Test")
        with self.assertRaises(SignatureError):
            SheetImport(self.signatures).sheet(self.store.get("mutter"), self.tmp / "x.pdf")
        self.assertFalse((self.signatures.root / "mutter").exists())

    def test_preparation_makes_paper_transparent_and_trims(self):
        picture = SignatureSheetBuilder().single(Scribble(10, 10, 200))   # grey-white paper with margins
        cut = InkImage(picture).cutout()
        self.assertEqual(cut.mode, "RGBA")
        self.assertLess(cut.width, picture.width - 20, "trimmed")
        self.assertLess(cut.height, picture.height - 20)
        alpha = cut.getchannel("A")
        self.assertEqual(alpha.getpixel((0, 0)), 0, "paper is transparent")
        self.assertEqual(alpha.getextrema()[1], 255, "ink is opaque")
        r, g, b, _ = cut.getpixel((0, 0))
        self.assertGreater(b, r + 50, "the ink colour (blue) is kept")
        self.assertIsNone(InkImage(Image.new("RGB", (100, 50), (240, 240, 238))).cutout(), "no ink, no cut-out")

    def test_set_from_picture_and_pdf_area(self):
        builder = SignatureSheetBuilder()
        path = self.tmp / "u.png"
        builder.single().save(path, dpi=(150, 150))
        variant = SheetImport(self.signatures).single(self.me, path)
        self.assertEqual((variant.number, variant.pen), (1, "kuli"))
        pdf = builder.write_pdf(self.tmp / "blatt.pdf", [builder.page()])
        felt = SheetImport(self.signatures).single(self.me, pdf, page=1, area=(30, 842 - 120, 380, 842 - 50))
        self.assertEqual((felt.number, felt.pen), (2, "filzstift"))
        self.assertTrue(self.signatures.image_path(self.me, felt).is_file())
        with self.assertRaises(SignatureError):
            SheetImport(self.signatures).single(self.me, pdf, page=1, area=(0, 0, 700, 900))

    def test_sheet_import_scattered_upside_down_with_shadows_and_dots(self):
        builder = SignatureSheetBuilder()
        front = builder.page(shadows=[(300, 760)], dots=[(500, 30), (575, 820), (560, 400)], upside_down=True)
        back = builder.page(scribbles=[], shadows=[(40, 60), (45, 360)])
        pdf = builder.write_pdf(self.tmp / "blatt.pdf", [front, back])

        preview = SheetImport(self.signatures).sheet(self.me, pdf, pages=[1], turn=180, dry_run=True)
        self.assertEqual(self.signatures.variants(self.me), [], "a dry run stores nothing")
        kept = [i for i in preview if i.finding.kept]
        self.assertEqual(len(kept), len(SCATTERED))
        self.assertEqual(sorted(i.pen for i in kept), ["filzstift"] * 2 + ["kuli"] * 7)
        self.assertTrue(all(not i.finding.unsure for i in kept), [i.finding.unsure for i in kept])
        self.assertEqual(sum(i.finding.status == SheetFinding.DOT for i in preview), 3)
        self.assertEqual(sum(i.finding.status == SheetFinding.PALE for i in preview), 1, "the grey shadow")
        felt = [i.finding for i in kept if i.pen == "filzstift"]
        self.assertEqual({f.pen.colour for f in felt}, {"schwarz"})
        upright = felt[0].image
        alpha = upright.getchannel("A")
        top_half = alpha.crop((0, 0, alpha.width, alpha.height // 2))
        right_end = alpha.crop((alpha.width - 10, 0, alpha.width, alpha.height))
        self.assertGreater(right_end.crop((0, alpha.height // 2, 10, alpha.height)).getextrema()[1], 0,
                           "upright: the final stroke ends low on the right")
        self.assertGreater(top_half.getextrema()[1], 0)

        back_only = SheetImport(self.signatures).sheet(self.me, pdf, pages=[2])
        self.assertFalse([i for i in back_only if i.finding.kept], "show-through never becomes a variant")
        self.assertTrue(all(i.finding.status == SheetFinding.PALE for i in back_only))

        stored = SheetImport(self.signatures).sheet(self.me, pdf, pages=[1], turn=180)
        variants = self.signatures.variants(self.me)
        self.assertEqual([v.number for v in variants], list(range(1, 10)))
        self.assertEqual([v.pen for v in variants], [i.pen for i in stored if i.finding.kept])
        self.assertTrue(all(self.signatures.image_path(self.me, v).is_file() for v in variants))

    def test_touching_signatures_are_marked_unsure_not_silently_merged(self):
        builder = SignatureSheetBuilder()
        crowded = [Scribble(40, 60, 200, seed=2), Scribble(40, 200, 200, seed=3), Scribble(40, 340, 200, seed=4),
                   Scribble(300, 60, 220, seed=5), Scribble(300, 104, 220, seed=6)]   # the last two touch
        findings = SheetSplitter(150).split(builder.page(crowded))
        kept = [f for f in findings if f.kept]
        self.assertEqual(len(kept), 4)
        merged = [f for f in kept if f.box[0] > 500]
        self.assertEqual(len(merged), 1)
        self.assertIn("verschmolzen", merged[0].unsure)
        near = [Scribble(40, 60, 200, seed=2), Scribble(40, 128, 200, seed=3), Scribble(40, 400, 200, seed=4)]
        flagged = [f for f in SheetSplitter(150).split(builder.page(near)) if f.kept]
        self.assertEqual(len(flagged), 3)
        self.assertEqual(sum("dicht" in f.unsure for f in flagged), 2)

    def test_random_choice_only_among_sure_ballpoint_variants(self):
        self.own_signatures("kuli", "filzstift", "kuli", "kuli")
        self.signatures.set_pen(self.me, 4, "kuli")
        variants = self.signatures.variants(self.me)
        unsure = self.signatures.add(self.me, InkImage(SignatureSheetBuilder().single()).cutout(), "kuli", "Blatt",
                                     unsure=True)
        shared = random.Random(3)
        with mock.patch.object(SignatureChooser, "rng_factory", staticmethod(lambda: shared)):
            drawn = {SignatureChooser().choose([*variants, unsure]).number for _ in range(60)}
        self.assertEqual(drawn, {1, 3, 4})
        self.assertEqual(SignatureChooser().choose(variants, pen="filzstift").number, 2)
        self.assertEqual(SignatureChooser().choose([*variants, unsure], number=5).number, 5)
        with self.assertRaises(SignatureError):
            SignatureChooser().choose([v for v in variants if v.pen == "filzstift"])
        with self.assertRaises(SignatureError):
            SignatureChooser().choose(variants, number=99)
        self.assertFalse(self.signatures.set_pen(self.me, 5, "kuli", sure=True).unsure)

    def test_remove_and_overview(self):
        self.own_signatures("kuli", "filzstift", "kuli")
        gone = self.signatures.remove(self.me, [2])
        self.assertEqual([v.number for v in gone], [2])
        self.assertEqual([v.number for v in self.signatures.variants(self.me)], [1, 3])
        self.own_signatures("kuli")
        self.assertEqual(self.signatures.variants(self.me)[-1].number, 4, "numbers are not reused")
        items = [(v, Image.open(self.signatures.image_path(self.me, v)).convert("RGBA"))
                 for v in self.signatures.variants(self.me)]
        sheet = ContactSheet().render(items)
        self.assertEqual(sheet.size, (3 * ContactSheet.TILE[0], ContactSheet.TILE[1] + ContactSheet.LABEL))
        self.signatures.remove(self.me, None)
        self.assertFalse(self.signatures.folder("ich").exists())

    def test_page_picture_turns_clockwise(self):
        image = Image.new("RGB", (40, 20), "white")
        ImageDraw.Draw(image).rectangle((0, 0, 4, 4), fill="black")
        path = self.tmp / "p.png"
        image.save(path)
        turned = PagePicture.load(path, turn=90).image
        self.assertEqual(turned.size, (20, 40))
        self.assertEqual(turned.getpixel((18, 1)), (0, 0, 0), "top left goes to top right")
        with self.assertRaises(SignatureError):
            PagePicture.load(path, turn=45)


if __name__ == "__main__":
    unittest.main()
