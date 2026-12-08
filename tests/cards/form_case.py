"""Test base for forms and signatures: a card store with invented persons and an account, the invented SEPA form
(FormPdfBuilder), the real template folder regeln/formulare (committed, no values) and a signature store."""
import datetime
import random
from unittest import mock

from cards.card_case import NEW_IBAN, CardCase
from cards.form_pdf_builder import FormPdfBuilder
from cards.signature_sheet_builder import Scribble, SignatureSheetBuilder
from papierkram.analysis.rules_root import RulesRoot
from papierkram.cards.forms.form_fill import FormFill
from papierkram.cards.forms.form_templates import FormTemplates
from papierkram.cards.private_output_path import PrivateOutputPath
from papierkram.cards.signature.ink_image import InkImage
from papierkram.cards.signature.signature_chooser import SignatureChooser
from papierkram.cards.signature.signature_store import SignatureStore
from papierkram.core.data_dir import DataDir

DAY = datetime.date(2026, 12, 8)


class FormCase(CardCase):
    def setUp(self):
        super().setUp()
        self.data_dir = DataDir(self.tmp / "daten")
        self.store.root = self.data_dir.cards
        self.editor.store = self.store
        self.signatures = SignatureStore.of(self.data_dir)
        self.templates = FormTemplates(DataDir.repo_root() / RulesRoot.DIR_NAME / FormTemplates.DIR_NAME)
        self.out = self.tmp / "ausgabe"
        self.out.mkdir()
        self.fill = FormFill(self.store, self.templates, self.signatures, PrivateOutputPath(self.data_dir))
        self.form = FormPdfBuilder.sepa().write(self.tmp / "formular" / "mandat.pdf")
        patcher = mock.patch.object(SignatureChooser, "rng_factory", staticmethod(lambda: random.Random(7)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def family(self):
        self.person("ich", vorname="Hans", nachname="Muster", rolle="ich", anrede="Herr", strasse="Musterweg",
                    hausnummer="3", plz="12345", ort="Musterstadt", geburtsdatum="01.03.1980")
        self.person("mutter", vorname="Erika", nachname="Muster", rolle="mutter", anrede="Frau", strasse="Altweg",
                    hausnummer="1", plz="12345", ort="Altstadt", geburtsdatum="02.04.1952")
        self.account("giro", bank="Sparkasse Erfundenland Nord-Süd-West", bank_formular="Spk Erfundenland",
                     bank_kurz="Sparkasse", iban=NEW_IBAN, bic="TESTDEFFXXX", inhaber=["ich"])

    def own_signatures(self, *pens):
        """one stored signature per pen, cut from invented scribbles"""
        builder = SignatureSheetBuilder()
        me = self.store.get("ich")
        for pen in pens:
            cut = InkImage(builder.single(Scribble(10, 10, 200, pen=pen))).cutout()
            self.signatures.add(me, cut, pen, "Test")
