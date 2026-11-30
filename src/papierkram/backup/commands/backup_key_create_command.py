"""papierkram backup key create: generate the age key, store it in the Credential Manager and show
it once for the password manager."""
from __future__ import annotations

from ...cli.command import Command
from ..age_cipher import AgeCipher


class BackupKeyCreateCommand(Command):
    requires_init = False

    def run(self, args, ctx) -> int:
        store = ctx.key_store
        identity = store.create()
        out = ctx.output
        out.info(f"Gunnar, der neue Sicherungsschlüssel liegt in der Windows-Anmeldeinformations"
                 f"verwaltung unter '{store.service}'.")
        out.info("Lege ihn JETZT im Passwortmanager ab - ohne ihn ist die Cloud-Sicherung wertlos:")
        out.line()
        out.line(identity)
        out.line()
        out.info(f"Öffentlicher Teil (nicht geheim): {AgeCipher(identity).recipient}")
        out.info("Später wieder anzeigen: 'papierkram backup key show'.")
        return 0
