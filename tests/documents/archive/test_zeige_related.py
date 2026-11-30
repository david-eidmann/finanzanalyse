"""'dokumente zeige': documents of the same mail name each other ('Gehört zusammen', --json 'zugehoerig')."""
import datetime as dt
import hashlib
import json

from documents.archive.archive_case import ArchiveCase
from finanzanalyse.documents.archive.provenance import Provenance

A = b"%PDF-1.4 erfundener Anhang"
B = b"erfundener Schriftwechsel"
C = b"%PDF-1.4 erfunden, ohne Mail"


def mail(anhang):
    return Provenance.mail(datum=dt.date(2026, 11, 26), absender="Beispiel <a@beispiel.example>", betreff="Frage",
                           anhang=anhang, message_id="gleich@beispiel.example")


def sha(content):
    return hashlib.sha256(content).hexdigest()


class ZeigeRelatedTest(ArchiveCase):
    def test_both_directions(self):
        self.put(A, slug="anhang", titel="Anhang Rechnung", herkunft=(mail("Rechnung.pdf"),))
        self.put(B, slug="schriftwechsel", titel="Schriftwechsel Frage", name="Schriftwechsel.mailtext",
                 herkunft=(mail(""),))
        self.put(C, slug="allein", titel="Allein")
        for one, other in ((A, B), (B, A)):
            code, out, err = self.finanz("dokumente", "zeige", sha(one)[:8], "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out)["zugehoerig"], [sha(other)])
            code, out, _ = self.finanz("dokumente", "zeige", sha(one)[:8])
            self.assertIn("Gehört zusammen (dieselbe Mail):", out)
            self.assertIn(sha(other)[:8], out)
        code, out, _ = self.finanz("dokumente", "zeige", sha(C)[:8])
        self.assertNotIn("Gehört zusammen", out)
        self.assertEqual(json.loads(self.finanz("dokumente", "zeige", sha(C)[:8], "--json")[1])["zugehoerig"], [])
