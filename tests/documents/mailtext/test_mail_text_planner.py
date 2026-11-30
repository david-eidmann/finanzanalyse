"""Conversations (grouping, companions), holding back and address exclusion of 'dokumente mailtexte'."""
import dataclasses
import unittest

from documents.mailtext.catalog_samples import CatalogSamples as S


class GroupingTest(unittest.TestCase):
    def test_monthly_invoices_stay_single_and_a_reply_joins_the_last(self):
        sender = "rechnung@mobilfunk.example"
        bills = [S.mail("Neue Mobilfunkrechnung", sender=sender, date=f"2026-0{m}-03T08:00:00") for m in (1, 2, 3)]
        reply = S.own("Re: Neue Mobilfunkrechnung", to=sender, date="2026-03-05T09:00:00", finance="telekom")
        plan = S.plan([*bills, reply])
        self.assertEqual([(bills[2].id, reply.id), (bills[1].id,), (bills[0].id,)],
                         [c.mail_ids for c in plan.conversations])          # newest first
        self.assertEqual("mobilfunk.example", plan.conversations[0].counterpart)
        self.assertEqual(4, plan.counts.seeds)
        self.assertEqual(1, plan.counts.study_rule_documents)               # the study glued all four

    def test_two_persons_at_one_mailbox_domain_are_two_conversations(self):
        anna = S.mail("Rechnung Kuchen", sender="anna@web.de")
        bert = S.mail("Re: Rechnung Kuchen", sender="bert@web.de", date="2026-01-11T10:00:00")
        plan = S.plan([anna, bert])
        self.assertEqual({("anna@web.de",), ("bert@web.de",)}, {(c.counterpart,) for c in plan.conversations})

    def test_companion_joins_and_excluded_address_does_not(self):
        confirmation = S.mail("Auftragsbestätigung 123", sender="vertrieb@werkstatt.example")
        answer = S.own("AW: Auftragsbestätigung 123", to="vertrieb@werkstatt.example")
        shared = S.mail("AW: Auftragsbestätigung 123", sender="vertrieb@werkstatt.example",
                        to="info@firma.example", date="2026-01-13T10:00:00")
        plan = S.plan([confirmation, answer, shared], archived={confirmation.message_key},
                      addresses=["info@firma.example"])
        (conversation,) = plan.conversations
        self.assertEqual((confirmation.id, answer.id), conversation.mail_ids)
        self.assertEqual([False, True], [m.seed for m in conversation.members])
        self.assertEqual((1, 1, 1), (plan.counts.seeds, plan.counts.companions, plan.counts.address_dropped))
        self.assertEqual(1, plan.counts.by_reason["anhang_im_archiv"])
        self.assertEqual((), plan.held_back)                                 # an excluded address never holds back


class HoldBackTest(unittest.TestCase):
    def held(self, plan):
        return [(h.conversation.mail_ids, h.handle, h.pattern, h.origin) for h in plan.held_back]

    def test_handles(self):
        payslip = S.mail("Lohnabrechnung März", sender="buero@arbeitgeber.example", finance="steuer")
        to_lawyer = S.own("Vertrag Wohnung", to="Kanzlei <post@kanzlei.example>")
        contract = S.mail("Mitgliedschaft Turnverein", sender="kasse@turnverein.example")
        company = S.mail("Ihr Vertrag", sender="vertrieb@lieferant.example", account="imap.firma.example")
        entries = [payslip, to_lawyer, contract, company]
        plan = S.plan(entries, ids=[contract.id], senders=["kanzlei.example"], accounts=["firma"])
        self.assertEqual(sorted([((payslip.id,), "betreff", "*lohn*", "regeln"),
                                 ((to_lawyer.id,), "absender", "kanzlei.example", "aufruf"),
                                 ((contract.id,), "id", str(contract.id), "aufruf"),
                                 ((company.id,), "konto", "firma", "aufruf")]), sorted(self.held(plan)))
        self.assertEqual((), plan.conversations)
        rules = dataclasses.replace(S.rules(), hold_message_ids=(contract.message_key,))
        plan = S.plan([contract], rules=rules)
        self.assertEqual([((contract.id,), "id", contract.message_key, "regeln")], self.held(plan))

    def test_hit_on_a_companion_holds_the_whole_conversation_back(self):
        confirmation = S.mail("Auftragsbestätigung 77", sender="vertrieb@werkstatt.example")
        answer = S.own("AW: Auftragsbestätigung 77", to="vertrieb@werkstatt.example")
        plan = S.plan([confirmation, answer], archived={confirmation.message_key}, ids=[confirmation.id])
        self.assertEqual([((confirmation.id, answer.id), "id", str(confirmation.id), "aufruf")], self.held(plan))
        self.assertEqual((), plan.conversations)


class HoldSpreadTest(unittest.TestCase):
    """a forward carries the held text into another conversation (other counterpart)"""

    def held(self, plan):
        return [(h.conversation.mail_ids, h.handle, h.pattern, h.through_subject) for h in plan.held_back]

    def test_forward_of_a_mail_held_by_id_or_sender_is_held_too(self):
        letter = S.mail("Kündigung Mietvertrag", sender="ra@kanzlei.example", date="2026-01-10T10:00:00")
        forward = S.own("WG: Kündigung Mietvertrag", to="vermieter@vermietung.example", date="2026-01-12T10:00:00")
        cases = (({"ids": [letter.id]}, "id", str(letter.id)),
                 ({"senders": ["kanzlei.example"]}, "absender", "kanzlei.example"))
        for hold, handle, pattern in cases:
            with self.subTest(handle):
                plan = S.plan([letter, forward], **hold)
                self.assertEqual((), plan.conversations)
                self.assertEqual(sorted([((letter.id,), handle, pattern, ""),
                                         ((forward.id,), handle, pattern, "kündigung mietvertrag")]),
                                 sorted(self.held(plan)))

    def test_forward_of_a_shared_mailbox_mail_is_held_with_handle_adresse(self):
        shared = S.mail("Auftragserteilung 5", sender="kunde@kunde.example", to="info@firma.example")   # Gunnar reads it
        forward = S.own("WG: Auftragserteilung 5", to="buchhaltung@steuer.example")
        plan = S.plan([shared, forward], addresses=["info@firma.example"])
        self.assertEqual([((forward.id,), "adresse", "info@firma.example", "auftragserteilung 5")], self.held(plan))
        self.assertEqual("regeln", plan.held_back[0].origin)
        self.assertEqual(1, plan.counts.address_dropped)

    def test_generic_subject_without_evidence_stays_free(self):
        held = S.mail("Ihre Rechnung", sender="kasse@laden-a.example", date="2026-01-10T10:00:00")
        other_shop = S.own("Re: Ihre Rechnung", to="kasse@laden-b.example", date="2026-01-11T10:00:00")
        late = S.own("WG: Ihre Rechnung", to="berater@steuer.example", date="2026-09-01T10:00:00")
        plan = S.plan([held, other_shop, late], ids=[held.id])
        self.assertEqual([((held.id,), "id", str(held.id), "")], self.held(plan))
        self.assertEqual({(other_shop.id,), (late.id,)}, {c.mail_ids for c in plan.conversations})

    def test_an_id_that_holds_nothing_is_reported(self):
        plan = S.plan([S.mail("Ihre Rechnung")], ids=[999999])
        self.assertEqual((("999999", "aufruf"),), plan.unmatched_ids)


if __name__ == "__main__":
    unittest.main()
