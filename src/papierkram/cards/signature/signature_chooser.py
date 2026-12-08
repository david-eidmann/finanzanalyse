"""Which of Gunnar's signatures goes onto a form: a given number, or one drawn at random among the variants of the
wanted pen ('kuli' by default, 'filzstift', 'alle'); unsure variants of a sheet import are never drawn. The random
source is the class attribute rng_factory (system randomness) - tests replace it with a seeded random.Random."""
from __future__ import annotations

import random

from .signature_error import SignatureError
from .signature_variant import SignatureVariant


class SignatureChooser:
    PEN_CHOICES = ("kuli", "filzstift", "alle")
    DEFAULT_PEN = "kuli"
    rng_factory = random.SystemRandom

    def choose(self, variants: list[SignatureVariant], pen: str = DEFAULT_PEN,
               number: int | None = None) -> SignatureVariant:
        if number is not None:
            found = next((v for v in variants if v.number == number), None)
            if found is None:
                known = ", ".join(str(v.number) for v in variants) or "keine"
                raise SignatureError(f"keine Unterschrift Nr. {number} (vorhanden: {known})")
            return found
        if pen not in self.PEN_CHOICES:
            raise SignatureError(f"--stift {pen!r}: erlaubt {', '.join(self.PEN_CHOICES)}")
        pool = [v for v in variants if not v.unsure and (pen == "alle" or v.pen == pen)]
        if not pool:
            have = ", ".join(f"{v.number} ({v.pen}{', unsicher' if v.unsure else ''})" for v in variants) or "keine"
            raise SignatureError(f"keine sichere Unterschrift mit Stift {pen!r} (vorhanden: {have}) - Gunnar, "
                                 "'papierkram karten unterschrift stift …' setzt den Stift, --unterschrift-nr N "
                                 "nimmt eine bestimmte")
        return self.rng_factory().choice(pool)
