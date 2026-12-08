"""The cards are part of the encrypted cloud backup (mirrored tree 'karten') and come back with --karten."""
import datetime
import unittest

from cards.signature_sheet_builder import SignatureSheetBuilder
from papierkram.backup.backup_restorer import BackupRestorer
from papierkram.backup.backup_service import BackupService
from papierkram.backup.mirrored_tree import MirroredTree
from papierkram.cards.card_editor import CardEditor
from papierkram.cards.card_store import CardStore
from papierkram.cards.signature.ink_image import InkImage
from papierkram.cards.signature.signature_store import SignatureStore
from papierkram.core.data_dir import DataDir
from support.backup_fixture import BackupFixture

DAY = datetime.date(2026, 12, 1)


class CardsBackupTest(BackupFixture):
    def test_cards_are_mirrored_and_restored(self):
        store = CardStore.of(self.data_dir)
        card = CardEditor(store).create("person", "vater", {"vorname": "Hans", "nachname": "Muster"})
        result = self.service.run(DAY)
        self.assertEqual(result.targets[1].uploaded["karten"], 1)
        self.assertTrue((self.cloud / "karten_manifest.json.age").is_file())
        self.assertNotIn(b"Muster", b"".join(p.read_bytes() for p in (self.cloud / "karten").iterdir()))

        card, _ = CardEditor(store).update("vater", {"ort": "Musterstadt"})
        self.assertEqual(self.service.run(DAY).targets[1].uploaded["karten"], 1, "a changed card goes up again")

        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        report = BackupRestorer(BackupService(fresh, self.config, self.keys)).restore("cloud", day=DAY,
                                                                                      trees=["karten"])
        self.assertTrue(report.ok, report.problems)
        back = CardStore.of(fresh).get("vater")
        self.assertEqual(back.path.read_text(encoding="utf-8"), card.path.read_text(encoding="utf-8"))
        self.assertEqual(back.get("ort"), "Musterstadt")

    def test_signatures_are_part_of_the_cards_tree(self):
        store = CardStore.of(self.data_dir)
        me = CardEditor(store).create("person", "ich", {"vorname": "Hans", "nachname": "Muster", "rolle": "ich"})
        cut = InkImage(SignatureSheetBuilder().single()).cutout()
        SignatureStore.of(self.data_dir).add(me, cut, "kuli", "Test")
        tree = next(t for t in MirroredTree.for_data_dir(self.data_dir) if t.name == "karten")
        self.assertEqual(sorted(tree.files()), ["personen/ich.toml", "unterschriften/ich/1.png",
                                                "unterschriften/ich/index.toml"])
        self.assertEqual(self.service.run(DAY).targets[1].uploaded["karten"], 3)


if __name__ == "__main__":
    unittest.main()
