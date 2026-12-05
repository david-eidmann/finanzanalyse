"""'scan stand' with batches: it always fetches while batches are open (Gunnar 2026-12-05: asks the API under the run
lock, fetches into the inbox and writes the ledger line of every fetched answer; without an open batch it asks
nothing; without key or while a run holds the lock: a clear line and the local status, exit code 0), the cost line
'davon über Batch', --batch-verwerfen (preview, then only with --ja); 'scan lauf --dry-run' names both prices
(immediate and through --batch, with the honest number of rounds). FakeBatchSdk, invented data."""
import json
from decimal import Decimal
from unittest import mock

from documents.scan.test_scan_batch_reading import FAKE_LOCAL, ScanBatchCase
from papierkram.documents.transcription.transcriber_factory import TranscriberFactory


class BatchStandTest(ScanBatchCase):
    def stand(self, *argv, api: bool = False) -> tuple[str, str]:
        factory = (mock.patch.object(TranscriberFactory, "create", side_effect=self.transcriber) if api else
                   mock.patch.object(TranscriberFactory, "create", side_effect=AssertionError("offline")))
        with factory:
            code, out, err = self.cli("scan", "stand", *argv)
        self.assertEqual(0, code, out + err)
        return out, err

    def test_status_fetches_and_books_once(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.run_lauf("--batch")
        batch_id = self.sdk.last_batch_id()
        data = json.loads(self.stand("--json", api=True)[0])
        self.assertEqual(1, len(data["batch"]["offen"]))
        self.assertEqual(batch_id, data["batch"]["offen"][0]["id"])
        self.assertEqual(2, data["batch"]["offen"][0]["anfragen"])
        self.assertEqual("lesen", data["batch"]["offen"][0]["stufe"])
        self.assertEqual(0, data["abgeholt"]["abgeholt"])
        text = self.stand(api=True)[0]
        self.assertIn(batch_id, text)
        self.assertIn("Stufe 'lesen'", text)
        self.assertIn("1 Batch(es) laufen noch", text)
        self.sdk.finish()
        data = json.loads(self.stand("--json", api=True)[0])
        self.assertEqual(2, data["abgeholt"]["abgeholt"])
        self.assertEqual([], data["batch"]["offen"])
        self.assertEqual(2, data["batch"]["im_eingang"])
        lines = self.ledger()
        self.assertEqual(2, len(lines), "W1: the ledger line is written when the answer is fetched")
        self.assertTrue(all(e["batch"] and e["batch_id"] == batch_id and e["anfrage"] for e in lines))
        self.assertFalse((self.data / "archivlauf.lock").exists(), "the run lock is released")
        out = self.stand()[0]          # nothing open: no API asked (the offline factory would raise)
        self.assertIn("2 Antwort(en), schon im Kostenbuch", out)
        lauf = self.run_lauf("--batch")
        self.assertEqual(2, lauf["lesen"]["anzahl"]["aus_batch"])
        self.assertEqual(lines, self.ledger(), "the stage writes no second line for a fetched answer")
        self.assertEqual([], list(self.store().paths.batch_inbox.glob("*.json")))
        data = json.loads(self.stand("--json")[0])
        self.assertEqual(2, data["batch"]["kosten_aufrufe"])
        out = self.stand()[0]
        self.assertIn("davon über Batch: 2 Aufruf(e)", out)
        self.assertIn("Batch: nichts offen", out)

    def test_no_key_shows_the_local_status(self):
        from papierkram.documents.transcription.errors import ApiKeyMissingError
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        with mock.patch.object(TranscriberFactory, "create", side_effect=ApiKeyMissingError("kein API-Schlüssel")):
            code, out, err = self.cli("scan", "stand")
        self.assertEqual(0, code, out + err)
        self.assertIn("Batch-Stand nicht abgefragt: kein API-Schlüssel", out)
        self.assertIn("Stufe 'lesen'", out, "the local status follows")
        with mock.patch.object(TranscriberFactory, "create", side_effect=ApiKeyMissingError("kein API-Schlüssel")):
            code, out, err = self.cli("scan", "stand", "--json")
        self.assertEqual(0, code, out + err)
        data = json.loads(out)
        self.assertIn("kein API-Schlüssel", data["abgeholt"]["fehler"])
        self.assertEqual(1, len(data["batch"]["offen"]))

    def test_busy_run_lock_shows_the_local_status(self):
        from papierkram.documents.intake.archive_run_busy_error import ArchiveRunBusyError
        from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        self.sdk.finish()
        busy = ArchiveRunBusyError("die Laufsperre hält ein anderer Lauf")      # another process holds it
        with mock.patch.object(ArchiveRunLock, "__enter__", side_effect=busy):
            out = self.stand(api=True)[0]
        self.assertIn("Batch-Stand nicht abgefragt: die Laufsperre hält ein anderer Lauf", out)
        self.assertIn("Stufe 'lesen'", out)
        self.assertEqual([], self.ledger(), "nothing fetched while a run holds the lock")

    def test_n3_a_batch_submitted_while_stand_waits_for_the_lock_is_kept(self):
        """a run that submits and releases the lock between stand's first look at the book and its lock: stand
        reads the book again under the lock and does not write back a copy without the run's new batch"""
        from papierkram.documents.intake.archive_run_lock import ArchiveRunLock
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=1)
        self.run_lauf("--batch")
        self.sdk.finish()
        enter, ran = ArchiveRunLock.__enter__, []

        def run_ends_in_the_window(lock):
            if not ran:
                ran.append(True)
                self.feed(self.quick, "Scan2026-01-06_101500.pdf", pages=1, seed=7)
                self.run_lauf("--batch")                    # fetches B1, submits B2, releases the lock
            return enter(lock)

        with mock.patch.object(ArchiveRunLock, "__enter__", run_ends_in_the_window):
            self.stand(api=True)
        self.assertEqual(2, len(self.sdk.created))
        second = self.sdk.last_batch_id()
        self.assertEqual([second], [e.id for e in self.book().entries()], "the run's new batch stays in the book")

    def test_discard_preview_then_only_with_ja(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=2)
        self.run_lauf("--batch")
        batch_id = self.sdk.last_batch_id()
        out = self.stand("--batch-verwerfen", "B1")[0]
        self.assertIn("Vorschau", out)
        self.assertIn("2 Anfrage(n)", out)
        self.assertIn("--ja", out)
        self.assertEqual(1, len(self.book().entries()), "the preview changes nothing")
        self.assertFalse(self.sdk.batch(batch_id).ended, "not canceled")
        out = self.stand("--batch-verwerfen", "B1", "--ja", api=True)[0]
        self.assertIn("Verworfen", out)
        self.assertEqual([], self.book().entries())
        self.assertTrue(self.sdk.batch(batch_id).ended, "canceled at Anthropic")
        data = self.run_lauf("--batch")
        self.assertEqual(2, data["lesen"]["anzahl"]["eingereicht"], "the requests are asked again")
        self.assertEqual(2, len(self.sdk.created))
        code, out, err = self.cli("scan", "stand", "--batch-verwerfen", "B9")
        self.assertEqual(1, code)
        self.assertIn("nicht offen", err)
        code, out, err = self.cli("scan", "stand", "--ja")
        self.assertNotEqual(0, code)

    def test_dry_run_names_both_prices(self):
        self.feed(self.quick, "Scan2026-01-05_101500.pdf", pages=3)
        with FAKE_LOCAL:
            data = self.lauf("--dry-run")
            code, out, err = self.cli("scan", "lauf", "--dry-run")
        self.assertEqual(0, code, out + err)
        preview = data["vorschau_daten"]
        batch = preview["batch"]
        self.assertEqual({"lesen_usd_von", "lesen_usd_bis", "ordnen_usd", "ordnen_batch_usd", "koepfe_usd",
                          "gesamt_usd_von", "gesamt_usd_bis", "runden"}, set(batch))
        immediate = Decimal(preview["schaetzung_usd"])
        self.assertEqual((immediate / 2).quantize(Decimal("0.01")), Decimal(batch["lesen_usd_von"]))
        self.assertLess(Decimal(batch["lesen_usd_von"]), Decimal(batch["lesen_usd_bis"]))
        self.assertLess(Decimal(batch["lesen_usd_bis"]), immediate)
        self.assertEqual(Decimal(preview["ordnen_usd"]), Decimal(batch["ordnen_usd"]))
        self.assertLess(Decimal(batch["gesamt_usd_bis"]), Decimal(preview["schaetzung_gesamt_usd"]))
        self.assertIn("Kostenschätzung über Batch (--batch): Lesen", out)
        self.assertIn("typisch 5-10 Runden", out)
        self.assertNotIn("--batch-ordnen", out)
        grouping_batch = Decimal(batch["ordnen_batch_usd"])
        self.assertEqual(Decimal(batch["gesamt_usd_von"]),
                         Decimal(batch["lesen_usd_von"]) + grouping_batch + Decimal(batch["koepfe_usd"]),
                         "--batch sends the grouping at half price too")
        self.assertEqual([], self.sdk.created)
        self.assertFalse(self.store().paths.batch_file.exists())
