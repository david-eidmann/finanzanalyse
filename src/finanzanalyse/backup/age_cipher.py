"""age encryption (https://age-encryption.org/v1) via pyrage, X25519 keys. Files written here
can be decrypted with the standard 'age' tool: age -d -i key.txt file.age > file."""
from __future__ import annotations

from pathlib import Path

import pyrage
from pyrage import x25519

from ..core.atomic_writer import AtomicWriter
from ..core.errors import BackupError, BackupKeyError


class AgeCipher:
    def __init__(self, identity: str):
        try:
            self._identity = x25519.Identity.from_str(identity.strip())
        except Exception as e:  # pyrage raises its own IdentityError / ValueError
            raise BackupKeyError("Der Sicherungsschlüssel ist kein gültiger age-Schlüssel "
                                 "(AGE-SECRET-KEY-1...)") from e
        self.recipient = str(self._identity.to_public())

    @staticmethod
    def generate_identity() -> str:
        return str(x25519.Identity.generate())

    def encrypt_file(self, source: Path, target: Path) -> Path:
        with AtomicWriter(target).temp_file() as tmp:
            pyrage.encrypt_file(str(source), str(tmp), [self._identity.to_public()])
        return Path(target)

    def decrypt_file(self, source: Path, target: Path) -> Path:
        try:
            with AtomicWriter(target).temp_file() as tmp:
                pyrage.decrypt_file(str(source), str(tmp), [self._identity])
        except (pyrage.DecryptError, OSError) as e:  # pyrage reports a corrupt payload as OSError
            raise BackupError(f"{Path(source).name} lässt sich nicht entschlüsseln "
                              f"(falscher Schlüssel oder beschädigt): {e}") from e
        return Path(target)

    def encrypt_bytes(self, data: bytes) -> bytes:
        return pyrage.encrypt(data, [self._identity.to_public()])

    def decrypt_bytes(self, data: bytes, label: str) -> bytes:
        try:
            return pyrage.decrypt(data, [self._identity])
        except (pyrage.DecryptError, OSError) as e:
            raise BackupError(f"{label} lässt sich nicht entschlüsseln: {e}") from e
