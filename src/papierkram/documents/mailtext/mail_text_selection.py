"""Which mails of the index are selected (seeds) for 'dokumente mailtexte': rule 2 of the study, all
words and lists from regeln/mailtexte.toml (MailTextRules).

A mail Gunnar wrote counts as a finance mail (for the finance-only kinds and korrespondenz) also when a
recipient's domain alone makes a mail finance relevant (MailTextRules.finance_recipient) - the index judges
only the sender, which for his own mail is his own mailbox.

A mail is a seed when it is not deleted, not only in folders without post ([mail] ohne_ordner - FolderExclusion:
drafts, templates, outbox; one live copy elsewhere keeps it), no attachment of it is archived (by message key), no
address of it is excluded ([mail] ohne_adresse - AddressExclusion) and its kind is taken - or, when
the subject would not take it, an address of it (sender, To or Cc; for a 'von:' entry only the sender,
for an 'an:' entry only To/Cc of a mail Gunnar wrote) is a listed correspondent (MailTextRules.correspondent: settings.toml [mailtexte] korrespondenten, then [korrespondenten]
adressen); that rescue beats the advertising words, the kinds that are not taken and the mass senders,
never a marketing sender (unless Gunnar wrote the mail). Each seed carries the rule that took it (the
kind's name, korrespondenz, korrespondent or korrespondent_privat, each + '_von' or '_an' for such an entry).
Every other mail gets ONE reason: adresse_ausgeschlossen, geloescht, ordner_ausgeschlossen, anhang_im_archiv,
werbung, the kind's name, massenabsender, korrespondenz (when [korrespondenz] aufnehmen = false) or keine_regel.

The pool for grouping holds every mail that is not deleted, not address-excluded and not folder-excluded (seeds
and the possible companions: a draft is no companion either); the others are only counted."""
from __future__ import annotations

from collections import Counter

from ...mail.mail_catalog_entry import MailCatalogEntry
from ..mailsource.address_exclusion import AddressExclusion
from ..mailsource.folder_exclusion import FolderExclusion
from .conversation_member import ConversationMember
from .mail_text_rules import MailTextRules
from .subject_line import SubjectLine


class MailTextSelection:
    ADDRESS_DROPPED = "adresse_ausgeschlossen"
    DELETED = "geloescht"
    FOLDER_DROPPED = "ordner_ausgeschlossen"
    ARCHIVED = "anhang_im_archiv"
    ADVERTISING = "werbung"
    MASS_SENDER = "massenabsender"
    CORRESPONDENCE = "korrespondenz"
    NO_RULE = "keine_regel"

    def __init__(self, rules: MailTextRules, addresses: AddressExclusion, folders: FolderExclusion,
                 archived_attachment_keys: frozenset[str]):
        self.rules = rules
        self.addresses = addresses
        self.folders = folders
        self.archived = archived_attachment_keys

    def kind_of(self, entry: MailCatalogEntry, own: bool) -> tuple[str, bool | None]:
        """(kind, keep) exactly as the study's kinds.py: advertising words first; a marketing sender
        demotes every kept kind that is not strong unless Gunnar wrote the mail; then the kinds in
        order (finance-only kinds only for finance mails); then correspondence"""
        kind, keep, _ = self._classify(entry, own)
        return kind, keep

    def _classify(self, entry: MailCatalogEntry, own: bool) -> tuple[str, bool | None, bool]:
        """(kind, keep, also from mass senders); a listed correspondent takes what the subject does not"""
        kind, keep, from_mass_senders = self._by_subject(entry, own)
        if keep is not True and (own or not self.rules.is_marketing_sender(entry.from_domain)):
            found = self.rules.correspondent(entry, own)
            if found is not None:
                return found[0], True, True
        return kind, keep, from_mass_senders

    def _by_subject(self, entry: MailCatalogEntry, own: bool) -> tuple[str, bool | None, bool]:
        rules = self.rules
        subject = SubjectLine(entry.subject)
        bare = subject.bare
        if rules.ad_subject is not None and rules.ad_subject.search(bare):
            return self.ADVERTISING, False, True
        marketing = rules.is_marketing_sender(entry.from_domain)
        finance = bool(entry.finance_class) or (own and rules.finance_recipient(entry) is not None)
        for kind in rules.kinds:
            if kind.matches(bare, finance):
                if kind.take and marketing and not own and not kind.strong:
                    return self.ADVERTISING, False, True
                return kind.name, kind.take, kind.from_mass_senders
        if marketing and not own:
            return self.ADVERTISING, False, True
        if finance and (own or subject.is_reply):
            return self.CORRESPONDENCE, rules.take_correspondence, True
        return "sonstiges", None, True

    def reason(self, entry: MailCatalogEntry, own: bool) -> str | None:
        """None for a seed, else the one reason it is not selected"""
        return self.judge(entry, own)[0]

    def judge(self, entry: MailCatalogEntry, own: bool) -> tuple[str | None, str]:
        """(None, the rule that took it) for a seed, else (the one reason it is not selected, '')"""
        if self.addresses.match(entry.addresses) is not None:
            return self.ADDRESS_DROPPED, ""
        if entry.deleted:
            return self.DELETED, ""
        if self.folders.match(entry.places) is not None:
            return self.FOLDER_DROPPED, ""
        if entry.message_key in self.archived:
            return self.ARCHIVED, ""
        kind, keep, from_mass_senders = self._classify(entry, own)
        if keep is None:
            return self.NO_RULE, ""
        if not keep:
            return kind, ""
        if not from_mass_senders and not own and self.rules.is_mass_sender(entry.from_domain):
            return self.MASS_SENDER, ""
        return None, kind

    def select(self, entries: list[MailCatalogEntry]
               ) -> tuple[list[ConversationMember], Counter, list[tuple[ConversationMember, str]]]:
        """(pool: every mail that is neither deleted nor address- or folder-excluded, with its seed flag; the reasons
        of all mails that are not seeds; the address-excluded mails with their address - they hold back
        conversations of the same subject, ConversationHoldSpread)"""
        pool, reasons, dropped = [], Counter(), []
        for entry in entries:
            own = self.rules.is_own(entry)
            reason, rule = self.judge(entry, own)
            if reason is not None:
                reasons[reason] += 1
            if reason == self.ADDRESS_DROPPED:
                dropped.append((ConversationMember(entry=entry, seed=False, own=own),
                                self.addresses.match(entry.addresses)))
            if reason in (self.ADDRESS_DROPPED, self.DELETED, self.FOLDER_DROPPED):
                continue
            pool.append(ConversationMember(entry=entry, seed=reason is None, own=own, rule=rule))
        return pool, reasons, dropped
