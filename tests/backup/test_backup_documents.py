"""The document archive (daten/dokumente) as the second mirrored tree next to daten/bank:
mutable files re-uploaded without a warning, restore, verify, forged manifests. Invented data."""
import datetime
import io
import json
import unittest
from unittest import mock

import pyrage
from pyrage import x25519

from papierkram.backup.age_cipher import AgeCipher
from papierkram.backup.backup_restorer import BackupRestorer
from papierkram.backup.backup_service import BackupService
from papierkram.backup.backup_verifier import BackupVerifier
from papierkram.backup.mirrored_tree import MirroredTree
from papierkram.core.config import Config
from papierkram.core.data_dir import DataDir
from papierkram.core.errors import BackupError
from papierkram.core.file_hash import FileHash
from support.backup_fixture import BackupFixture
from support.cli_case import CliCase
from support.fake_keyring import FakeKeyring

DAY = datetime.date(2026, 3, 15)
NEXT_DAY = DAY + datetime.timedelta(days=1)
STEM = "2026-03-01_beispielwerke-abrechnung_0a1b2c3d"
ORIGINAL = b"%PDF-1.4 erfundenes Dokument\n" + bytes(range(256)) * 4
SIDECAR = '+++\nid = "{}"\ntags = ["rechnung"]\n+++\n\nErfundener Text.\n'


class DocumentTreeTest(BackupFixture):
    def setUp(self):
        super().setUp()
        folder = self.data_dir.documents / "2026"
        folder.mkdir(parents=True)
        self.original = folder / f"{STEM}.pdf"
        self.original.write_bytes(ORIGINAL)
        self.sidecar = folder / f"{STEM}.md"
        self.sidecar.write_text(SIDECAR.format(FileHash.sha256(self.original)), encoding="utf-8")
        self.tree = self.service.tree("dokumente")

    def manifest(self):
        return self.service.load_manifest(self.keys.cipher(), self.tree)

    def fresh_service(self):
        fresh = DataDir(self.tmp / "neuer_rechner" / "daten")
        return fresh, BackupService(fresh, self.config, self.keys)

    def forge_manifest(self, files: dict) -> None:
        """only the public key is needed to put a manifest into the cloud folder"""
        recipient = x25519.Recipient.from_str((self.cloud / "recipient.txt").read_text(encoding="utf-8").strip())
        doc = json.dumps({"version": 1, "files": files}).encode("utf-8")
        (self.cloud / "dokumente_manifest.json.age").write_bytes(pyrage.encrypt(doc, [recipient]))

    # --- run ---------------------------------------------------------------------------
    def test_run_uploads_both_trees_under_their_own_names(self):
        result = self.service.run(DAY)
        self.assertTrue(result.ok, result.errors)
        cloud = result.targets[1]
        self.assertEqual(cloud.uploaded, {"bank": 1, "dokumente": 2, "karten": 0, "mail_entwuerfe": 0})
        self.assertIn("2 neue Datei(en) in dokumente", cloud.describe())
        self.assertTrue((self.cloud / "bank_manifest.json.age").is_file(), "bank layout unchanged")
        self.assertTrue((self.cloud / "bank" / f"{FileHash.sha256(self.bank_file)}.age").is_file())
        for p in (self.original, self.sidecar):
            self.assertTrue((self.cloud / "dokumente" / f"{FileHash.sha256(p)}.age").is_file(), p.name)
        self.assertEqual(sorted(self.manifest().entries), [f"2026/{STEM}.md", f"2026/{STEM}.pdf"])
        names = " ".join(str(p.relative_to(self.cloud)) for p in self.cloud.rglob("*"))
        self.assertNotIn("beispielwerke", names, "cloud names must not reveal document names")
        bank = self.service.load_manifest(self.keys.cipher(), self.service.tree("bank"))
        self.assertEqual(list(bank.entries), ["testbank/4711/2026-03_umsatz.csv"], "trees stay apart")

    def test_unchanged_run_uploads_nothing(self):
        self.service.run(DAY)
        result = self.service.run(NEXT_DAY)
        self.assertEqual(result.targets[1].uploaded, {"bank": 0, "dokumente": 0, "karten": 0, "mail_entwuerfe": 0})
        self.assertEqual(result.warnings, [])

    def test_changed_sidecar_is_uploaded_again_without_warning_and_old_copy_stays(self):
        self.service.run(DAY)
        old_sha = FileHash.sha256(self.sidecar)
        self.sidecar.write_text(SIDECAR.format("0" * 64).replace("rechnung", "rechnung\", \"bezahlt"),
                                encoding="utf-8")
        new_sha = FileHash.sha256(self.sidecar)
        result = self.service.run(NEXT_DAY)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.warnings, [], "a mutable tree changes by design")
        self.assertEqual(result.targets[1].uploaded["dokumente"], 1)
        entry = self.manifest().entries[f"2026/{STEM}.md"]
        self.assertEqual((entry.sha256, entry.replaced, entry.added), (new_sha, [old_sha], "2026-03-16"))
        self.assertTrue((self.cloud / "dokumente" / f"{old_sha}.age").is_file())
        self.assertTrue((self.cloud / "dokumente" / f"{new_sha}.age").is_file())

    def test_file_changing_while_it_is_encrypted_is_stored_under_its_real_hash(self):
        real_encrypt = AgeCipher.encrypt_file
        calls = []

        def encrypt_then_edit(cipher, source, target):
            done = real_encrypt(cipher, source, target)
            if source.name.endswith(".md") and not calls:
                calls.append(source)
                source.write_text("während der Sicherung gespeichert", encoding="utf-8")
            return done

        hashed_before = FileHash.sha256(self.sidecar)
        with mock.patch.object(AgeCipher, "encrypt_file", encrypt_then_edit):
            self.assertTrue(self.service.run(DAY).ok)
        now = FileHash.sha256(self.sidecar)
        self.assertEqual(self.manifest().entries[f"2026/{STEM}.md"].sha256, now)
        self.assertFalse((self.cloud / "dokumente" / f"{hashed_before}.age").exists(),
                         "no blob named after content it does not hold")
        self.assertTrue(BackupVerifier(self.service).verify(full=True).ok)

    def test_empty_or_missing_archive_folder_is_fine(self):
        for p in (self.original, self.sidecar):
            p.unlink()
        self.assertTrue(self.service.run(DAY).ok)
        (self.data_dir.documents / "2026").rmdir()
        self.data_dir.documents.rmdir()
        result = self.service.run(NEXT_DAY)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(result.targets[1].uploaded["dokumente"], 0)
        report = BackupVerifier(self.service).verify(full=True)
        self.assertTrue(report.ok, report.problems)
        self.assertIn("0 von 0 Archivdateien", " ".join(report.lines))

    def test_scratch_and_system_files_are_not_backed_up(self):
        folder = self.original.parent
        for name in ("temp_halb.md", "Thumbs.db", "desktop.ini", ".versteckt"):
            (folder / name).write_text("x", encoding="utf-8")
        (self.data_dir.documents / ".obsidian").mkdir()
        (self.data_dir.documents / ".obsidian" / "app.json").write_text("{}", encoding="utf-8")
        self.service.run(DAY)
        self.assertEqual(sorted(self.manifest().entries), [f"2026/{STEM}.md", f"2026/{STEM}.pdf"])

    def test_broken_document_manifest_does_not_stop_the_bank_mirror(self):
        self.service.run(DAY)
        (self.cloud / "dokumente_manifest.json.age").write_bytes(b"kaputt")
        new_bank = self.bank_file.with_name("2026-04_umsatz.csv")
        new_bank.write_text("Buchung;Betrag\n01.04.2026;-1,00\n", encoding="utf-8")
        result = self.service.run(NEXT_DAY)
        self.assertFalse(result.ok)
        self.assertIn("Archivdateien (dokumente)", result.targets[1].error)
        self.assertTrue((self.cloud / "bank" / f"{FileHash.sha256(new_bank)}.age").is_file())
        self.assertEqual((self.cloud / "dokumente_manifest.json.age").read_bytes(), b"kaputt",
                         "an unreadable manifest is never overwritten")

    # --- verify ------------------------------------------------------------------------
    def test_verify_checks_the_archive_and_finds_a_missing_blob(self):
        self.service.run(DAY)
        report = BackupVerifier(self.service).verify(full=True)
        self.assertTrue(report.ok, report.problems)
        self.assertIn("2 von 2 Archivdateien gesichert, 2 entschlüsselt", " ".join(report.lines))
        (self.cloud / "dokumente" / f"{FileHash.sha256(self.original)}.age").unlink()
        report = BackupVerifier(self.service).verify()
        self.assertIn(f"Archivdatei 2026/{STEM}.pdf ist noch nicht", " ".join(report.problems))
        full = BackupVerifier(self.service).verify(full=True)
        self.assertIn(f"Kopie von dokumente/2026/{STEM}.pdf fehlt", " ".join(full.problems))

    def test_verify_finds_a_file_without_manifest_entry(self):
        self.service.run(DAY)
        (self.original.parent / "2026-03-02_nachtrag_11223344.pdf").write_bytes(b"%PDF erfunden")
        report = BackupVerifier(self.service).verify()
        self.assertEqual(len(report.problems), 1, report.problems)
        self.assertIn("Archivdatei 2026/2026-03-02_nachtrag_11223344.pdf", report.problems[0])

    def test_verify_finds_a_missing_document_manifest(self):
        self.service.run(DAY)
        (self.cloud / "dokumente_manifest.json.age").unlink()
        report = BackupVerifier(self.service).verify()
        self.assertEqual(len(report.problems), 2, report.problems)
        self.assertIn("1 von 1 Bankdateien", " ".join(report.lines), "the bank tree is still checked")

    # --- restore -----------------------------------------------------------------------
    def test_restore_brings_original_and_sidecar_back(self):
        self.service.run(DAY)
        fresh, service = self.fresh_service()
        report = BackupRestorer(service).restore("cloud", day=DAY, trees=["dokumente"])
        self.assertTrue(report.ok, report.problems)
        for p in (self.original, self.sidecar):
            back = fresh.documents / "2026" / p.name
            self.assertEqual(FileHash.sha256(back), FileHash.sha256(p))
        self.assertFalse(any(fresh.bank.rglob("*.csv")), "only the tree asked for")
        text = " ".join(report.lines)
        self.assertIn("Archivdateien (dokumente): 2 wiederhergestellt, 0 waren schon da", text)
        self.assertIn("papierkram dokumente reindex", text)

    def test_restore_never_overwrites_a_later_edit(self):
        self.service.run(DAY)
        self.sidecar.write_text("später von Hand geändert", encoding="utf-8")
        self.original.unlink()
        self.db.close()
        report = BackupRestorer(self.service).restore("local", trees=["dokumente"])
        self.assertTrue(report.ok, report.problems)
        self.assertEqual(self.sidecar.read_text(encoding="utf-8"), "später von Hand geändert")
        self.assertEqual(self.original.read_bytes(), ORIGINAL)
        self.assertIn("lokal anders", " ".join(report.lines))

    # --- removed, moved, skipped (review fixes) -----------------------------------------
    def test_file_removed_during_the_run_is_left_out(self):
        extra = self.original.with_name("2026-03-02_beispiel_99999999.pdf")
        extra.write_bytes(b"%PDF-1.4 verschwindet")
        real_encrypt = AgeCipher.encrypt_file

        def encrypt_and_remove(cipher, source, target):
            if source.name == self.original.name:
                extra.unlink(missing_ok=True)
            return real_encrypt(cipher, source, target)

        with mock.patch.object(AgeCipher, "encrypt_file", encrypt_and_remove):
            result = self.service.run(DAY)
        self.assertTrue(result.ok, result.errors)
        self.assertEqual(sorted(self.manifest().entries), [f"2026/{STEM}.md", f"2026/{STEM}.pdf"])

    def test_restore_does_not_resurrect_a_file_moved_by_hand(self):
        self.service.run(DAY)
        moved = self.data_dir.documents / "2025" / self.original.name
        moved.parent.mkdir()
        self.original.rename(moved)
        self.service.run(NEXT_DAY)
        self.db.close()
        report = BackupRestorer(self.service).restore("local", trees=["dokumente"])
        self.assertTrue(report.ok, report.problems)
        self.assertFalse(self.original.exists(), "not brought back at its old path")
        self.assertEqual(moved.read_bytes(), ORIGINAL)
        self.assertIn("unter einem anderen Pfad", " ".join(report.lines))

    def test_ignored_folder_names_follow_the_archive_rule(self):
        hidden = self.data_dir.documents / "temp_ordner"
        hidden.mkdir()
        (hidden / "x.pdf").write_bytes(b"x")
        self.service.run(DAY)
        self.assertEqual(sorted(self.manifest().entries), [f"2026/{STEM}.md", f"2026/{STEM}.pdf"])

    def test_restore_from_an_older_cloud_folder_without_document_manifest(self):
        self.service.run(DAY)
        (self.cloud / "dokumente_manifest.json.age").unlink()
        fresh, service = self.fresh_service()
        report = BackupRestorer(service).restore("cloud", trees=["bank", "dokumente"])
        self.assertTrue(report.ok, report.problems)
        self.assertIn("Archivdateien (dokumente): 0 wiederhergestellt", " ".join(report.lines))

    def test_forged_document_manifest_cannot_write_outside_the_archive(self):
        self.service.run(DAY)
        sha = FileHash.sha256(self.original)
        fresh, service = self.fresh_service()
        restorer = BackupRestorer(service)
        for path in ("../bank/boese.csv", "../../boese.pdf", "/boese.pdf", "C:/boese.pdf", "a\\..\\..\\boese.pdf"):
            with self.subTest(path=path):
                self.forge_manifest({path: {"sha256": sha, "size": 1, "added": "2026-03-15"}})
                report = restorer.restore("cloud", trees=["dokumente"])
                self.assertIn("unlesbar", " ".join(report.problems))
                self.assertEqual([p.name for p in self.tmp.rglob("boese.*")], [])
        self.forge_manifest({"2026/x.pdf": {"sha256": "../../db/x", "size": 1, "added": "2026-03-15"}})
        self.assertIn("unlesbar", " ".join(restorer.restore("cloud", trees=["dokumente"]).problems))

    def test_unknown_tree_is_refused_before_anything_changes(self):
        self.service.run(DAY)
        with self.assertRaisesRegex(BackupError, "Unbekannt"):
            BackupRestorer(self.service).restore("local", trees=["akten"])
        self.assertEqual(list(self.data_dir.backups.glob("finanz-before-restore-*")), [])


class MirroredTreeTest(BackupFixture):
    def test_local_path_stays_inside_the_root(self):
        tree = MirroredTree.for_data_dir(self.data_dir)[1]
        self.assertEqual(tree.local_path("2026/a.pdf"), self.data_dir.documents / "2026" / "a.pdf")
        for bad in ("../a.pdf", "2026/../../a.pdf", "C:/a.pdf", ".", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(BackupError):
                    tree.local_path(bad)


    def test_bank_tree_keeps_its_cloud_names(self):
        bank, documents, cards, drafts = MirroredTree.for_data_dir(self.data_dir)
        self.assertEqual((bank.name, bank.manifest_name, bank.immutable), ("bank", "bank_manifest.json.age", True))
        self.assertEqual((documents.name, documents.manifest_name, documents.immutable),
                         ("dokumente", "dokumente_manifest.json.age", False))
        self.assertEqual((cards.name, cards.root, cards.immutable), ("karten", self.data_dir.cards, False))
        self.assertEqual((drafts.name, drafts.root, drafts.immutable, drafts.restore_flag),
                         ("mail_entwuerfe", self.data_dir.mail_drafts, False, "--mail-entwuerfe"))
        self.assertEqual(self.service.layout.cloud_tree_blob(bank, "a" * 64), self.cloud / "bank" / ("a" * 64 + ".age"))


class RestoreDocumentsCommandTest(CliCase):
    def test_restore_dokumente_on_a_new_machine(self):
        self.assertEqual(self.cli("init", "--cloud-dir", str(self.cloud))[0], 0)
        code, out, _ = self.cli("backup", "key", "create")
        identity = next(line for line in out.splitlines() if line.startswith("AGE-SECRET-KEY-1"))
        doc = self.data / "dokumente" / "2026" / "2026-03-01_erfunden_0a1b2c3d.pdf"
        doc.parent.mkdir(parents=True)
        doc.write_bytes(ORIGINAL)
        code, out, err = self.cli("backup", "run")
        self.assertEqual(code, 0, out + err)
        self.assertIn("1 neue Datei(en) in dokumente", out)

        self.data = self.tmp / "neu"
        self.keyring = FakeKeyring()
        self.assertEqual(self.cli("backup", "key", "import", stdin=io.StringIO(identity + "\n"))[0], 0)
        code, out, err = self.cli("backup", "restore", "--source", "cloud", "--cloud-dir", str(self.cloud),
                                     "--settings", "--dokumente")
        self.assertEqual(code, 0, out + err)
        self.assertEqual((self.data / "dokumente" / "2026" / doc.name).read_bytes(), ORIGINAL)
        self.assertEqual(Config.load(self.data / "settings.toml").backup_cloud_dir, str(self.cloud))


if __name__ == "__main__":
    unittest.main()
