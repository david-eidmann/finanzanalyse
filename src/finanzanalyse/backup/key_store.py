"""The backup key (an age X25519 identity) in the Windows Credential Manager via keyring.

The service name comes from settings ([backup] keyring_service); tests pass a fake backend with
the keyring functions get_password / set_password / delete_password."""
from __future__ import annotations

import logging

from ..core.errors import BackupKeyError
from .age_cipher import AgeCipher

log = logging.getLogger("finanzanalyse.backup.key")


class KeyStore:
    USERNAME = "backup-age-identity"

    def __init__(self, service: str, backend=None):
        if backend is None:
            import keyring as backend  # imported late: only commands that need the key pay for it
        self.service = service
        self.backend = backend

    def get(self) -> str | None:
        return self.backend.get_password(self.service, self.USERNAME)

    def require(self) -> str:
        identity = self.get()
        if not identity:
            raise BackupKeyError(f"Kein Sicherungsschlüssel unter '{self.service}' in der "
                                 "Windows-Anmeldeinformationsverwaltung - 'finanz backup key create' "
                                 "(neu) oder 'finanz backup key import' (aus dem Passwortmanager)")
        return identity

    def cipher(self) -> AgeCipher:
        return AgeCipher(self.require())

    def create(self) -> str:
        """generate and store a new identity; refuses to overwrite an existing one"""
        if self.get():
            raise BackupKeyError(f"Unter '{self.service}' liegt schon ein Sicherungsschlüssel - "
                                 "ein neuer würde alle bisherigen Cloud-Sicherungen unlesbar machen")
        identity = AgeCipher.generate_identity()
        self.backend.set_password(self.service, self.USERNAME, identity)
        log.info("backup key created in keyring service %s", self.service)
        return identity

    def import_identity(self, identity: str, replace: bool = False) -> str:
        identity = identity.strip()
        AgeCipher(identity)  # validates
        existing = self.get()
        if existing and existing != identity and not replace:
            raise BackupKeyError(f"Unter '{self.service}' liegt ein anderer Schlüssel - "
                                 "nur mit --replace überschreiben")
        self.backend.set_password(self.service, self.USERNAME, identity)
        log.info("backup key imported into keyring service %s", self.service)
        return identity

    def delete(self) -> None:
        if self.get():
            self.backend.delete_password(self.service, self.USERNAME)
