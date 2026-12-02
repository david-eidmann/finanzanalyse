"""LocalFindings: the shared record of the local pre-work (to_dict/from_dict, strict validation)."""
import json
import unittest

from papierkram.documents.scan.local.local_findings import LocalFindings
from papierkram.documents.scan.local.local_scan_error import LocalScanError


class LocalFindingsTest(unittest.TestCase):
    def findings(self, **kw):
        base = dict(width_pt=587.5, height_pt=833.0, pixels=(2448, 3470), kind=LocalFindings.INHALT,
                    rotation=180, rotation_source=LocalFindings.SOURCE_OCR, rotation_sure=True, dhash="ab" * 32,
                    features={"ink_fraction": 0.1, "a": 2})
        base.update(kw)
        return LocalFindings(**base)

    def test_round_trip_through_json(self):
        f = self.findings()
        data = json.loads(json.dumps(f.to_dict()))
        self.assertEqual(LocalFindings.from_dict(data), f)
        self.assertEqual(data["pixels"], [2448, 3470])
        self.assertEqual(list(data["features"]), ["a", "ink_fraction"], "features sorted for stable files")

    def test_defaults_and_unknown_rotation(self):
        f = LocalFindings(width_pt=1, height_pt=2, pixels=(3, 4), kind=LocalFindings.LEER_SICHER)
        self.assertIsNone(f.rotation)
        self.assertEqual(f.rotation_source, "")
        self.assertEqual(LocalFindings.from_dict(f.to_dict()), f)

    def test_unknown_key_is_refused(self):
        data = self.findings().to_dict() | {"neu": 1}
        with self.assertRaisesRegex(LocalScanError, "neu"):
            LocalFindings.from_dict(data)

    def test_missing_key_is_refused(self):
        data = self.findings().to_dict()
        del data["kind"]
        with self.assertRaisesRegex(LocalScanError, "kind"):
            LocalFindings.from_dict(data)

    def test_invalid_values_are_refused(self):
        with self.assertRaises(LocalScanError):
            self.findings(kind="leer")
        with self.assertRaises(LocalScanError):
            self.findings(rotation=45)
        with self.assertRaises(LocalScanError):
            self.findings(rotation_source="ki")

    def test_kinds_constant(self):
        self.assertEqual(LocalFindings.KINDS, ("trenner", "leer_sicher", "leer_unsicher", "sichtschutz", "inhalt"))
