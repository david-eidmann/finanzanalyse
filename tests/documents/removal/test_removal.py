"""'papierkram dokumente entfernen' end to end with invented documents in a temp data dir: the preview changes
nothing, --ja needs a reason, an address selection spares a document with another provenance, version
links are repaired, booking links go into the record, a backup run after a removal deletes it from the
cloud copy, a restore skips it, a re-admitted document is backed up again."""
import datetime as dt

from documents.archive.archive_case import ArchiveCase
from papierkram.backup.backup_report import BackupReport
from papierkram.backup.backup_restorer import BackupRestorer
from papierkram.backup.backup_service import BackupService
from papierkram.backup.backup_verifier import BackupVerifier
from papierkram.backup.key_store import KeyStore
from papierkram.core.config import Config
from papierkram.documents.archive.provenance import Provenance
from papierkram.documents.removal.removal_record import RemovalRecord
from papierkram.mail.mail_index import MailIndex

SHARED = "info@firma.example"


def mail(sender: str, key: str, subject: str = "Rechnung") -> Provenance:
    return Provenance.mail(datum=dt.date(2026, 10, 1), absender=sender, betreff=subject, anhang="Rechnung.pdf",
                           message_id=key)


class RemovalTest(ArchiveCase):
    def setUp(self):
        super().setUp()
        self.only_shared = self.put(b"%PDF erfunden A", slug="a", titel="Rechnung A", absender="Firma",
                                    herkunft=(mail(f"Firma <{SHARED}>", "m1@x"),),
                                    frist=dt.date(2099, 1, 1), frist_text="Widerspruch")
        self.also_file = self.put(b"%PDF erfunden B", slug="b", titel="Rechnung B", name="b.pdf",
                                  herkunft=(mail(SHARED, "m2@x"), Provenance(Provenance.FILE, pfad="C:/x/b.pdf")))
        self.to_shared = self.put(b"%PDF erfunden C", slug="c", titel="Antwort C", name="c.pdf",
                                  herkunft=(mail("Gunnar <gunnar@privat.example>", "m3@x"),))
        self.private = self.put(b"%PDF erfunden D", slug="d", titel="Privat D", name="d.pdf",
                                herkunft=(mail("Gunnar <gunnar@privat.example>", "m4@x"),))
        index = MailIndex(self.data / "mail_index.db")
        for key, sender, to in (("m1@x", SHARED, "gunnar@privat.example"), ("m3@x", "gunnar@privat.example",
                                                                             f"{SHARED}, dritte@x.example"),
                                ("m4@x", "gunnar@privat.example", "freund@privat.example")):
            index.conn.execute("INSERT INTO message (message_key, from_addr, to_addrs, indexed_at) VALUES (?, ?, ?, ?)",
                               (key, sender, to, "2026-11-30T00:00:00"))
        index.close()

    def entfernen(self, *argv):
        return self.cli("dokumente", "entfernen", *argv)

    def files(self) -> dict:
        return {p.relative_to(self.data).as_posix(): p.read_bytes()
                for p in sorted((self.data / "dokumente").rglob("*")) if p.is_file()}

    def test_preview_removes_nothing_and_ja_needs_a_reason(self):
        before = self.files()
        code, out, err = self.entfernen("--mail-adresse", SHARED)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Vorschau: 2 Dokument(e) würden entfernt - nichts geändert", out)
        self.assertIn("hat offen: Frist", err + out)
        self.assertIn("bleibt: " + self.also_file.sha256[:8], out)
        code, out, err = self.entfernen(self.only_shared.sha256[:8], "--ja")
        self.assertEqual(code, 1)
        self.assertIn("ohne Grund", err)
        code, _, _ = self.entfernen(self.only_shared.sha256[:8], "--ja", "--grund", "  ")
        self.assertEqual(code, 1)
        self.assertEqual(self.files(), before, "preview and refused runs change nothing")
        self.assertFalse((self.data / "dokumente" / RemovalRecord.FILE_NAME).exists())

    def test_address_selection_removes_only_documents_from_that_address(self):
        transaction = self.booking()
        self.db.execute("INSERT INTO document_link (document_path, document_sha256, transaction_id, linked_by) "
                        "VALUES (?, ?, ?, 'manual')", (self.only_shared.index_path, self.only_shared.sha256, transaction))
        code, out, err = self.entfernen("--mail-adresse", SHARED.upper(), "--ja", "--grund", "Sammelpostfach")
        self.assertEqual(code, 0, out + err)
        gone = {self.only_shared.sha256, self.to_shared.sha256}
        for doc in (self.only_shared, self.to_shared):
            self.assertFalse(doc.original_path.exists())
            self.assertFalse(doc.sidecar_path.exists())
        for doc in (self.also_file, self.private):
            self.assertTrue(doc.original_path.exists(), "another provenance keeps a document")
        self.assertEqual({r["sha256"] for r in self.db.query("SELECT sha256 FROM document")} & gone, set())
        self.assertEqual(self.db.query_one("SELECT count(*) AS n FROM document_link")["n"], 0)
        entries = RemovalRecord(self.ctx.data_dir).entries()
        self.assertEqual({e.id for e in entries}, gone)
        first = next(e for e in entries if e.id == self.only_shared.sha256)
        self.assertEqual((first.grund, first.titel, first.begleitdatei),
                         ("Sammelpostfach", "Rechnung A", self.only_shared.sidecar_sha256))
        self.assertEqual(first.buchungen[0]["buchung"], transaction)
        self.assertEqual(first.herkunft[0].message_id, "m1@x")
        code, out, _ = self.cli("dokumente", "reindex", "--pruefen")
        self.assertNotIn("entfernt.toml", out, "the record is no archive problem")
        code, out, _ = self.entfernen("--liste")
        self.assertIn("Grund: Sammelpostfach - bleibt draußen", out)

    def test_versions_are_repaired(self):
        main = self.put(b"%PDF Hauptdokument", slug="h", name="h.pdf", textabdruck="d" * 64)
        scan = self.put(b"%PDF Scan", slug="s", name="s.pdf", fassung_von=main.sha256)
        copy = self.put(b"%PDF Kopie", slug="k", name="k.pdf", fassung_von=main.sha256, textabdruck="e" * 64)
        code, out, err = self.entfernen(main.sha256[:8], "--ja", "--grund", "Test")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.store.find(copy.sha256).header.fassung_von, "", "born-digital file is the new main")
        self.assertEqual(self.store.find(scan.sha256).header.fassung_von, copy.sha256)
        before = self.store.find(copy.sha256).sidecar_sha256
        code, out, err = self.entfernen(scan.sha256[:8], "--ja", "--grund", "Test")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(self.store.find(copy.sha256).sidecar_sha256, before, "a removed version leaves its main alone")
        code, out, err = self.cli("dokumente", "reindex", "--pruefen")
        self.assertNotIn("fassung_von", out + err, "no link points into the void")

    def test_backup_after_removal_is_consistent(self):
        config = Config(backup_cloud_dir=str(self.tmp / "cloud"), backup_keyring_service="test-svc")
        keys = KeyStore("test-svc", backend=self.keyring)
        keys.create()
        service = BackupService(self.ctx.data_dir, config, keys)
        self.assertTrue(service.run(dt.date(2026, 11, 29)).ok)
        code, out, err = self.entfernen(self.private.sha256[:8], "--ja", "--grund", "Test")
        self.assertEqual(code, 0, out + err)
        tree = service.tree("dokumente")
        old_manifest = service.layout.cloud_tree_manifest(tree).read_bytes()
        blobs = [service.layout.cloud_tree_blob(tree, s) for s in (self.private.sha256, self.private.sidecar_sha256)]
        self.assertTrue(all(b.is_file() for b in blobs))
        self.also_file.original_path.unlink()       # merely missing (no record): stays in the backup
        result = service.run(dt.date(2026, 11, 30))
        self.assertTrue(result.ok, result.errors)
        self.assertIn("1 entfernte Dokumente aus der Sicherung gelöscht", result.targets[1].describe())
        self.assertFalse(any(b.is_file() for b in blobs), "blobs of the removed document are gone")
        manifest = service.load_manifest(keys.cipher(), tree)
        self.assertIsNone(manifest.entries[RemovalRecord.FILE_NAME].missing_since, "the record is backed up")
        removed = self.private.index_path.removeprefix("dokumente/")
        self.assertNotIn(removed, manifest.entries)
        self.assertNotIn(removed.rsplit(".", 1)[0] + ".md", manifest.entries)
        missing = self.also_file.index_path.removeprefix("dokumente/")
        self.assertEqual(manifest.entries[missing].missing_since, "2026-11-30", "only the record purges")
        report = BackupVerifier(service).verify(full=True)
        self.assertTrue(report.ok, report.problems)

        # an older manifest still listing the removed document: restore skips it
        service.layout.cloud_tree_manifest(tree).write_bytes(old_manifest)
        report = BackupReport()
        BackupRestorer(service)._restore_tree(report, tree)
        self.assertFalse(self.private.original_path.exists())
        self.assertTrue(self.also_file.original_path.exists(), "a merely missing file comes back")
        self.assertIn("1 von Gunnar entfernte(s) Dokument(e) nicht zurückgeholt", " ".join(report.lines))
        self.assertEqual(report.problems, [])

        # re-admitted: backed up again like any other file
        code, out, err = self.entfernen("--wiederzulassen", self.private.sha256[:8])
        self.assertEqual(code, 0)
        self.assertNotIn("scan lauf", out + err, "not from a scan stack: no hint to 'scan lauf'")
        again = self.put(b"%PDF erfunden D", slug="d", name="d.pdf")
        self.assertTrue(service.run(dt.date(2026, 12, 1)).ok)
        manifest = service.load_manifest(keys.cipher(), tree)
        self.assertEqual(manifest.entries[again.index_path.removeprefix("dokumente/")].sha256, self.private.sha256)
        self.assertTrue(service.layout.cloud_tree_blob(tree, self.private.sha256).is_file())
