"""A cached header call (scan/koepfe/<key>.json): an entry written before 'pseudonymisiert' and 'statt_privat'
existed stays readable unchanged (paid data); the two optional keys are written only when set and come back.
Invented data only."""
import unittest
from dataclasses import replace

from papierkram.documents.scan.filing.header_entry import HeaderEntry
from papierkram.documents.transcription.transcription_usage import TranscriptionUsage

HEADER = {"datum": "2026-01-05", "absender": "Kita Beispiel", "titel": "Anmeldung", "kurzname": "", "zusammenfassung": "",
          "tags": [], "betrag_cent": None, "faellig": None, "frist": None, "frist_text": "", "handlungsbedarf": "",
          "referenzen": []}
OLD = {"version": 1, "seiten": ["a" * 64], "modell": "", "prompt_version": 1, "usage": {}, "usd": "",
       "datum": "2026-12-01T10:00:00", "kopf": HEADER, "abschrift_sha256": "b" * 64,
       "bankregel": "D1: nennt 'X' von der private Namensliste (sicher) - ..."}


class HeaderEntryTest(unittest.TestCase):
    def test_an_old_entry_reads_as_before_and_writes_back_unchanged(self):
        entry = HeaderEntry.from_dict(dict(OLD), "alt.json")
        self.assertTrue(entry.private)
        self.assertIsNone(entry.pseudonymised)
        self.assertFalse(entry.replaces_private)
        self.assertEqual(OLD, entry.to_dict())

    def test_the_optional_keys_round_trip(self):
        old = HeaderEntry.from_dict({**OLD, "bankregel": ""}, "x.json")
        entry = replace(old, bank="", pseudonymised=7, replaces_private=True)
        data = entry.to_dict()
        self.assertEqual((7, True), (data["pseudonymisiert"], data["statt_privat"]))
        self.assertNotIn("bankregel", data)
        self.assertEqual(entry, HeaderEntry.from_dict(data, "x.json"))
        self.assertEqual(7, entry.to_result("text", 1, TranscriptionUsage("claude-sonnet-5-5", 0, 0), "m").pseudonymised)

