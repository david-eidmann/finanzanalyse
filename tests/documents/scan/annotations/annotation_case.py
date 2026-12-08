"""Base case of the annotation tests: the invented stack of ReviewCase with a plan (D1 = 1.1 1.2 1.3, D2 = 2.2)
and helpers to write a download of the review page - the fixture browser_export.json is the format the page's
script writes ('@<ref>' stands for the page hash, '@stapel' for the store's identity)."""
from __future__ import annotations

import json
from pathlib import Path

from documents.scan.review.review_case import ReviewCase
from papierkram.documents.scan.annotations.annotation_file import AnnotationFile
from papierkram.documents.scan.annotations.annotation_store import AnnotationStore

FIXTURE = Path(__file__).with_name("browser_export.json")


class AnnotationCase(ReviewCase):
    def setUp(self):
        super().setUp()
        self.plan(["1.1", "1.2", "1.3"], ["2.2"])
        self.stack = AnnotationFile.stack_id(self.store().feeds())

    def fill(self, text: str) -> str:
        text = text.replace('"@stapel"', json.dumps(self.stack))
        for ref in sorted(self.hash, key=len, reverse=True):
            text = text.replace(f'"@{ref}"', json.dumps(self.hash[ref]))
        return text

    def fixture(self, name: str = "scan_anmerkungen_2026-12-08_2210.json") -> Path:
        path = self.tmp / name
        path.write_text(self.fill(FIXTURE.read_text(encoding="utf-8")), encoding="utf-8")
        return path

    def export(self, entries: list[dict], name: str = "scan_anmerkungen_2026-12-08_2300.json", **top) -> Path:
        """a download with these entries ('@1.2' for hashes allowed)"""
        data = {"format": "papierkram-scan-anmerkungen", "version": 1, "stapel": "@stapel",
                "erstellt": "2026-12-08T22:00:00.000Z", "eintraege": entries}
        data.update(top)
        path = self.tmp / name
        path.write_text(self.fill(json.dumps(data, ensure_ascii=False)), encoding="utf-8")
        return path

    def page(self, ref: str, **fields) -> dict:
        return dict({"ziel": "seite", "seite": f"@{ref}", "ref": ref, "zeit": "2026-12-08T22:00:00.000Z"}, **fields)

    def stored(self) -> AnnotationStore:
        return AnnotationStore.load(self.store().paths.annotations_file)

    def ok(self, *argv) -> str:
        code, out, err = self.cli("scan", "anmerkungen", *argv)
        self.assertEqual(0, code, out + err)
        return out

    def json_of(self, *argv) -> dict:
        return json.loads(self.ok(*argv, "--json"))
