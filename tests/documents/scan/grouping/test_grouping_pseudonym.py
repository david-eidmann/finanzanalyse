"""The grouping of 'scan lauf' goes out pseudonymised (GroupingCall): what the model sees, the answer mapped back
before it is cached, paid answers of the unmasked time stay valid (same key, no new call), an unknown
placeholder is an unusable answer, a protected term the call did not send is a notice, a broken term list
sends nothing, the clarification with images stays unmasked - and whether masking keeps the links the grouping
lives on (same sender, same customer number, same person) or breaks them. Invented names and numbers only."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from decimal import Decimal
from unittest import mock

from papierkram.core.config import Config
from papierkram.documents.pseudonym.placeholder import Placeholder as P
from papierkram.documents.pseudonym.pseudonym_terms import PseudonymTerms
from papierkram.documents.pseudonym.pseudonymiser import NOTE, Pseudonymiser
from papierkram.documents.scan.grouping.grouper import Grouper
from papierkram.documents.scan.grouping.grouping_pseudonym_error import GroupingPseudonymError
from papierkram.documents.scan.grouping.grouping_stage import GroupingStage
from papierkram.documents.scan.grouping.grouping_window import GroupingWindow
from papierkram.documents.scan.grouping.page_accounting import PageAccounting
from papierkram.documents.scan.grouping.page_view import PageView
from papierkram.documents.scan.grouping.scan_plan import ScanPlan
from papierkram.documents.scan.grouping.window_cache import WindowCache
from papierkram.documents.scan.scan_run_context import ScanRunContext
from papierkram.documents.scan.scan_run_options import ScanRunOptions

from .fake_grouping_model import FakeGroupingModel, answer, doc
from .fake_places import letter, stack

TERMS = {P.FIRST_NAME: ("Tilda",), P.FAMILY_NAME: ("Beispielmann",), P.PERSON: ("Konrad", "Gunnar"),
         P.PLACE: ("Musterstraße", "64999", "Beispielstadt"), P.COMPANY: ("Fabelwerk",)}
SETTINGS = {"pseudonym": {"personen": ["Konrad", "Gunnar"], "orte": ["Musterstraße", "64999", "Beispielstadt"],
                          "firmen": ["Fabelwerk"]}, "privat": {"nur_lokal": ["Tilda"], "familienname": "Beispielmann"}}
SECRETS = ("Konrad", "Beispielmann", "Tilda", "Musterstraße", "Beispielstadt", "Fabelwerk", "DE89370400440532013000",
           "VS-2026-004711", "0815-4711-99")


def pseudonymiser():
    return Pseudonymiser(PseudonymTerms(TERMS))


def invoice(month, page, total, **more):
    text = (f"Fabelwerk Versicherung, Musterstraße 3, 64999 Beispielstadt\nHerrn Konrad Beispielmann\n"
            f"Versicherungsnummer VS-2026-004711, Beitragsrechnung {month} Seite {page} von {total}\n"
            "IBAN DE89370400440532013000, Betrag 123,45 EUR")
    return letter("Fabelwerk Versicherung", f"Beitragsrechnung {month}", seite=page, total=total, text=text,
                  referenzen=[{"art": "Versicherungsnummer", "wert": "VS-2026-004711"}], **more)


class Seen:
    """a fake model that groups by the title the model sees and keeps what was sent"""

    def __init__(self, reply=None):
        self.model = FakeGroupingModel(reply or self.by_title)

    def by_title(self, offered, images):
        call = self.model.calls[-1]
        groups: dict[str, list[str]] = {}
        for ref in offered:
            block = re.search(rf"##### Seite {re.escape(ref)}\n(.*?)##### Ende Seite", call["text"], re.S).group(1)
            title = re.search(r"Titel: (.*)", block).group(1)
            groups.setdefault(title, []).append(ref)
        return answer([doc(refs, title=title) | {"absender": title.split()[-1]} for title, refs in groups.items()])


class MaskedWindowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = WindowCache(Path(self.tmp.name))
        self.places = stack([invoice("Januar", 1, 2), invoice("Januar", 2, 2), invoice("Februar", 1, 1)])

    def tearDown(self):
        self.tmp.cleanup()

    def run_grouper(self, model, places=None, plan=None, **kw):
        kw.setdefault("clarify", False)
        return Grouper(model, self.cache, pseudonymiser=kw.pop("pseudonymiser", pseudonymiser()), **kw).run(
            places or self.places, plan or ScanPlan())

    def test_the_model_sees_placeholders_and_the_plan_and_cache_hold_the_real_text(self):
        def reply(offered, images):
            sent = seen.model.calls[-1]["text"][len(NOTE):]          # the note has example placeholders
            company = re.search(r"\[FIRMA-\d+\]", sent).group()
            number = re.search(r"\[NUMMER-\d+\]", sent).group()
            return answer([doc(offered[:2], title=f"Beitragsrechnung Januar {number}") | {"absender": company},
                           doc(offered[2:], title="Beitragsrechnung Februar") | {"absender": company}])
        seen = Seen(reply)
        plan, report = self.run_grouper(seen.model)
        call = seen.model.calls[0]
        for secret in SECRETS:
            self.assertNotIn(secret, call["text"])
        self.assertTrue(call["text"].startswith(NOTE))
        self.assertIn("Angebotene Seiten (3): 1.1, 1.2, 1.3", call["text"])      # refs stay readable
        self.assertIn("123,45 EUR", call["text"])                                # amounts stay readable
        self.assertNotIn("Gunnar", call["system"])                               # system text: listed terms only
        self.assertEqual({d.sender for d in plan.documents}, {"Fabelwerk"})
        self.assertIn("VS-2026-004711", plan.documents[0].title)
        entry = json.loads(next(Path(self.tmp.name).glob("*.json")).read_text(encoding="utf-8"))
        self.assertIn("VS-2026-004711", json.dumps(entry["antwort"], ensure_ascii=False))
        self.assertNotRegex(json.dumps(entry["antwort"]), r"(FIRMA|NUMMER)-\d")
        self.assertGreater(entry["pseudonymisiert"]["ersetzungen"], 10)
        self.assertEqual(entry["pseudonymisiert"]["unbekannt"], [])
        self.assertEqual(report.pseudonymised_calls, 1)

    def test_an_unknown_placeholder_is_an_unusable_answer_paid_cached_and_failing_again(self):
        ledger = SimpleNamespace(rows=[], append=lambda *a, **k: ledger.rows.append(a))
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered) | {"absender": "[PERSON-9]"}]))
        plan, report = self.run_grouper(model, ledger=ledger)
        self.assertEqual(len(report.failures), 1)
        self.assertIn("PERSON-9", report.failures[0]["fehler"])
        self.assertEqual(len(ledger.rows), 1)                                    # paid
        self.assertTrue(all(d.confidence == "niedrig" for d in plan.documents))  # the local proposal
        self.assertTrue(PageAccounting(self.places, plan).summary().balanced)
        entry = json.loads(next(Path(self.tmp.name).glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(entry["pseudonymisiert"]["unbekannt"], ["PERSON-9"])
        again = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        _, report2 = self.run_grouper(again)
        self.assertEqual(again.calls, [])                                        # not paid twice
        self.assertIn("PERSON-9", report2.failures[0]["fehler"])

    def test_a_protected_term_the_call_did_not_send_is_a_notice_and_the_answer_is_kept(self):
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered, title="Brief an Tilda")]))
        plan, report = self.run_grouper(model)
        self.assertEqual(report.failures, [])
        self.assertEqual(plan.documents[0].title, "Brief an Tilda")
        self.assertEqual(len(report.notices()), 1)
        self.assertIn("Art VORNAME", report.notices()[0])
        self.assertNotIn("Tilda", report.notices()[0])

    def test_a_broken_term_list_sends_nothing_but_cached_windows_still_work(self):
        broken = Pseudonymiser.from_config(Config.from_dict({"pseudonym": {"personen": "Konrad"}}))
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        with self.assertRaises(GroupingPseudonymError):
            self.run_grouper(model, pseudonymiser=broken)
        self.assertEqual(model.calls, [])
        self.run_grouper(model)                                                  # pays once, cached
        again = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        _, report = self.run_grouper(again, pseudonymiser=broken)
        self.assertEqual((again.calls, report.paid_calls), ([], 0))

    def test_the_clarification_with_images_is_not_masked_without_images_it_is(self):
        def reply(offered, images):
            if len(model.calls) == 1:               # the window: one page stays unplaced -> clarification
                return answer([doc(offered[:2])], unplaced=[offered[2]])
            return answer([doc(offered[:2]), doc(offered[2:])])
        model = FakeGroupingModel(reply)
        self.run_grouper(model, clarify=True, image_source=lambda view: b"jpeg")
        clarify = [c for c in model.calls if c["images"]]
        self.assertTrue(clarify)
        self.assertIn("Beispielmann", clarify[0]["text"])
        self.assertIn("Gunnar", clarify[0]["system"])
        self.assertNotIn(NOTE, clarify[0]["text"])
        model = FakeGroupingModel(reply)
        Grouper(model, WindowCache(Path(self.tmp.name) / "ohne"), pseudonymiser=pseudonymiser(),
                image_source=lambda view: None).run(self.places, ScanPlan())
        clarify = model.calls[1:]
        self.assertTrue(clarify)
        self.assertEqual(clarify[0]["images"], [])
        self.assertNotIn("Beispielmann", clarify[0]["text"])                     # text only: masked


class PaidAnswersStayValidTest(unittest.TestCase):
    """the window key is the hash of the UNMASKED input: entries paid before the masking are found again"""

    def test_the_key_of_a_fixed_window_is_the_one_of_the_unmasked_time(self):
        places = stack([letter("Fabelwerk GmbH", "Rechnung", seite=1, total=1,
                               text="Rechnung an Konrad Beispielmann, Kundennummer 4711-0815")])
        views = tuple(PageView.all(places))
        window = GroupingWindow(span=views, offered=views, markers=(), pile_start=True, pile_end=False,
                                scans_end=True)
        # computed with the code of b0ce464 (before the grouping was masked); must never change by masking
        self.assertEqual(window.key("claude-opus-5-5", "high", 1),
                         "e564a0e57b519284196248baf1e88d0b0dca6268a8ca71d59d6aaf5e9291cc4b")

    def test_a_rerun_over_an_unchanged_stack_with_old_entries_pays_nothing(self):
        places = stack([invoice("Januar", 1, 2), invoice("Januar", 2, 2)], ["trenner:V1:Ordner"],
                       [invoice("März", 1, 1)])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ledger = SimpleNamespace(rows=[], append=lambda *a, **k: ledger.rows.append(a))
            store = SimpleNamespace(places=lambda: places, ledger=ledger, raw_path=lambda feed: root / "x.pdf",
                                    paths=SimpleNamespace(root=root / "scan", windows=root / "fenster",
                                                          plan_file=root / "stapel.json",
                                                          batch_file=root / "batch.json", batch_inbox=root / "batch"))
            rc = ScanRunContext(SimpleNamespace(config=Config.from_dict(SETTINGS)), store,
                                SimpleNamespace(group_model="claude-opus-5-5", clarify_model="claude-opus-5-5",
                                                separator_side="danach"),
                                ScanRunOptions(budget=Decimal(10)))

            def report():
                return SimpleNamespace(cost=Decimal(0), stage_reports={}, stopped=None, failed=False, notes=[])
            first = Seen()
            with mock.patch.object(GroupingStage, "make_client", return_value=first.model):
                GroupingStage(rc).run(report())
            paid = len(ledger.rows)
            self.assertGreaterEqual(paid, 2)
            for path in (root / "fenster").glob("*.json"):       # make them entries of the unmasked time
                data = json.loads(path.read_text(encoding="utf-8"))
                del data["pseudonymisiert"]
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            plan = (root / "stapel.json").read_text(encoding="utf-8")
            second = Seen()
            with mock.patch.object(GroupingStage, "make_client", return_value=second.model):
                r = report()
                GroupingStage(rc).run(r)
            self.assertEqual(second.model.calls, [])
            self.assertEqual(len(ledger.rows), paid)
            stage = r.stage_reports["ordnen"]
            self.assertEqual((stage.grouping.paid_calls, stage.grouping.usd), (0, Decimal(0)))
            self.assertIn("Ordnung: 0 Aufruf(e) bezahlt", stage.lines()[0])
            self.assertEqual(json.loads((root / "stapel.json").read_text(encoding="utf-8"))["dokumente"],
                             json.loads(plan)["dokumente"])


class LinkQualityTest(unittest.TestCase):
    """does masking keep the links between pages of one window? (what the model sees, per case)"""

    def sent(self, *pages):
        model = FakeGroupingModel(lambda offered, images: answer([doc(offered)]))
        with tempfile.TemporaryDirectory() as tmp:
            Grouper(model, WindowCache(Path(tmp)), pseudonymiser=pseudonymiser(), clarify=False).run(
                stack(list(pages)), ScanPlan())
        text = model.calls[0]["text"]
        return [re.search(rf"##### Seite 1\.{i}\n(.*?)##### Ende Seite", text, re.S).group(1)
                for i in range(1, len(pages) + 1)]

    @staticmethod
    def tags(block, kind):
        return set(re.findall(rf"\[{kind}-\d+\]", block))

    def test_the_same_sender_number_and_person_get_the_same_placeholder_on_every_page(self):
        a, b, c = self.sent(invoice("Januar", 1, 2), invoice("Januar", 2, 2), invoice("Februar", 1, 1))
        for kind in ("FIRMA", "NUMMER", "PERSON", "NACHNAME", "ORT", "IBAN"):
            self.assertTrue(self.tags(a, kind), kind)
            self.assertEqual(self.tags(a, kind), self.tags(b, kind), kind)
            self.assertEqual(self.tags(a, kind), self.tags(c, kind), kind)
        self.assertIn("Seite 2 von 2", b)                    # printed page counts stay readable
        self.assertIn("Januar", a)

    def test_name_order_case_umlaut_and_genitive_variants_keep_the_link(self):
        a, b, c = self.sent(letter("x", "t", text="Herrn Konrad Beispielmann, Musterstraße 3"),
                            letter("x", "t", text="BEISPIELMANN, KONRAD - Musterstr. 3"),
                            letter("x", "t", text="Beispielmanns Antrag, konrad, Musterstrasse 3"))
        for kind in ("PERSON", "NACHNAME", "ORT"):            # one placeholder for every spelling of a term
            self.assertEqual(len(self.tags(a + b + c, kind)), 1, kind)
            self.assertEqual(self.tags(a, kind), self.tags(c, kind), kind)
        self.assertIn("]s Antrag", c)                        # the genitive s stays outside

    def test_long_identifiers_link_only_when_written_the_same_way(self):
        a, b, c = self.sent(letter("x", "t", text="Vertrag VS-2026-004711"),
                            letter("x", "t", text="Vertrag VS-2026-004711"),
                            letter("x", "t", text="Vertrag VS 2026 004711"))
        self.assertEqual(self.tags(a, "NUMMER"), self.tags(b, "NUMMER"))
        self.assertNotIn("004711", a + b)
        self.assertNotEqual(self.tags(a, "NUMMER"), self.tags(c, "NUMMER"))  # other spacing: another placeholder

    def test_a_short_number_masked_only_where_it_is_labelled_breaks_the_link(self):
        a, b = self.sent(letter("x", "t", text="Kundennummer: 4711"), letter("x", "t", text="Ihre Nr. 4711"))
        self.assertTrue(self.tags(a, "NUMMER"))
        self.assertIn("4711", b)                             # unlabelled and short: readable, the model cannot link

    def test_an_ocr_variant_of_a_name_is_not_masked(self):
        a, b = self.sent(letter("x", "t", text="Herrn Konrad Beispielmann"),
                         letter("x", "t", text="Herrn Konrad Beispielrnann"))
        self.assertNotIn("Beispielmann", a)
        self.assertIn("Beispielrnann", b)                    # misread: neither masked nor linked to the other

    def test_a_name_split_by_a_line_break_hyphen_is_not_masked(self):
        a, = self.sent(letter("x", "t", text="Herrn Konrad Beispiel-\nmann"))
        self.assertIn("Beispiel-\nmann", a)


if __name__ == "__main__":
    unittest.main()
