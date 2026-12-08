"""The accounts of a Thunderbird profile with sender address and drafts/sent folders, read from prefs.js
(read only, like everything in the profile):

    mail.account.<a>.server = "serverN"        mail.account.<a>.identities = "id1,id2"
    mail.server.serverN.directory-rel = "[ProfD]ImapMail/imap.web.de"   (or .directory = absolute path)
    mail.identity.id1.useremail = "..."        mail.identity.id1.draft_folder = "imap://user%40host@host/DRAFTS"
                                               mail.identity.id1.fcc_folder   = "imap://user%40host@host/Sent"

The account name is the directory name, as in the mail index ('Konto = Verzeichnisname'). Accounts without an
identity (Local Folders) cannot send and are left out. A folder URI's path is URL-decoded: 'INBOX/Drafts'."""
from __future__ import annotations

import json
import re
from pathlib import PureWindowsPath
from urllib.parse import unquote, urlsplit

from .mail_error import MailError
from .thunderbird_account import ThunderbirdAccount
from .thunderbird_profile import ThunderbirdProfile


class ThunderbirdAccounts:
    PREF = re.compile(r'^\s*user_pref\("(?P<key>[^"]+)",\s*(?P<value>.*)\);\s*$')
    DEFAULT_DRAFTS, DEFAULT_SENT = "Drafts", "Sent"

    def __init__(self, profile: ThunderbirdProfile):
        self.profile = profile
        self._accounts: list[ThunderbirdAccount] | None = None

    def all(self) -> list[ThunderbirdAccount]:
        if self._accounts is None:
            self._accounts = self._read()
        return list(self._accounts)

    def find(self, name: str) -> ThunderbirdAccount:
        """the one account whose directory name equals or contains name (case ignored), e.g. 'web.de'"""
        wanted = name.strip().lower()
        accounts = self.all()
        exact = [a for a in accounts if a.account.lower() == wanted]
        matches = exact or [a for a in accounts if wanted and wanted in a.account.lower()]
        known = ", ".join(a.account for a in accounts) or "keine"
        if not matches:
            raise MailError(f"Konto {name!r} gibt es im Thunderbird-Profil nicht (Konten mit Absender: {known})")
        if len(matches) > 1:
            raise MailError(f"Konto {name!r} ist mehrdeutig ({', '.join(a.account for a in matches)}) - "
                            "den ganzen Namen angeben")
        return matches[0]

    # --- reading prefs.js -----------------------------------------------------------------------
    def _read(self) -> list[ThunderbirdAccount]:
        prefs_path = self.profile.path / "prefs.js"
        if not prefs_path.is_file():
            raise MailError(f"{prefs_path} fehlt - ohne prefs.js kenne ich weder Konten noch Absender")
        prefs = self.parse(prefs_path.read_text(encoding="utf-8", errors="replace"))
        accounts = []
        for key in sorted(k for k in prefs if re.fullmatch(r"mail\.account\.[^.]+\.server", k)):
            prefix = key[: -len(".server")]
            server = prefs[key]
            identities = [i.strip() for i in str(prefs.get(f"{prefix}.identities", "")).split(",") if i.strip()]
            directory = self._directory(prefs, server)
            if not identities or not directory:
                continue
            identity = f"mail.identity.{identities[0]}"
            address = str(prefs.get(f"{identity}.useremail", "")).strip()
            if not address:
                continue
            accounts.append(ThunderbirdAccount(
                account=directory, address=address,
                drafts_folder=self.folder_of(prefs.get(f"{identity}.draft_folder")) or self.DEFAULT_DRAFTS,
                sent_folder=self.folder_of(prefs.get(f"{identity}.fcc_folder")) or self.DEFAULT_SENT))
        return sorted(accounts, key=lambda a: a.account.lower())

    @classmethod
    def parse(cls, text: str) -> dict[str, object]:
        """key -> value of every user_pref line (strings JSON-decoded, other values as text)"""
        prefs: dict[str, object] = {}
        for line in text.splitlines():
            match = cls.PREF.match(line)
            if not match:
                continue
            raw = match.group("value").strip()
            value: object = raw
            if raw.startswith('"'):
                try:
                    value = json.loads(raw)
                except ValueError:
                    value = raw.strip('"')
            prefs[match.group("key")] = value
        return prefs

    @staticmethod
    def _directory(prefs: dict[str, object], server: object) -> str:
        """the account directory name of a server ('' if prefs.js names none)"""
        for kind in ("directory-rel", "directory"):
            value = str(prefs.get(f"mail.server.{server}.{kind}", "")).replace("\\\\", "\\")
            if value:
                return PureWindowsPath(value.replace("[ProfD]", "")).name
        return ""

    @staticmethod
    def folder_of(uri: object) -> str:
        """'imap://u%40h@h/INBOX/Drafts' -> 'INBOX/Drafts' ('' for no or an unusable URI)"""
        if not isinstance(uri, str) or "://" not in uri:
            return ""
        return unquote(urlsplit(uri).path).strip("/")
