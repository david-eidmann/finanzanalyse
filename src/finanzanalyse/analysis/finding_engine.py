"""All findings of one AnalysisRun, ranked: open ones by score (annual effect x confidence) descending,
then key; decided ones (finding_decision, also matched through Finding.alt_keys) keep their place in
that order but come after all open ones."""
from __future__ import annotations

import dataclasses
from collections.abc import Mapping, Sequence

from ..contracts.akte_record import AkteRecord
from .abo_detector import AboDetector
from .analysis_error import AnalysisError
from .analysis_run import AnalysisRun
from .ausgeblieben_detector import AusgebliebenDetector
from .bankgebuehr_detector import BankgebuehrDetector
from .bargeld_detector import BargeldDetector
from .beendet_detector import BeendetDetector
from .darlehen_detector import DarlehenDetector
from .doppelzahlung_detector import DoppelzahlungDetector
from .einmalzahlung_detector import EinmalzahlungDetector
from .finding import Finding
from .geschaeftlich_detector import GeschaeftlichDetector
from .inkasso_detector import InkassoDetector
from .kuendigungsfrist_detector import KuendigungsfristDetector
from .neu_detector import NeuDetector
from .preiserhoehung_detector import PreiserhoehungDetector
from .sollzins_detector import SollzinsDetector
from .trend_detector import TrendDetector
from .unklar_detector import UnklarDetector
from .versicherung_doppelt_detector import VersicherungDoppeltDetector


class FindingEngine:
    DETECTORS = (AboDetector, VersicherungDoppeltDetector, PreiserhoehungDetector, KuendigungsfristDetector,
                 BankgebuehrDetector, SollzinsDetector, DarlehenDetector, InkassoDetector, BargeldDetector,
                 EinmalzahlungDetector, TrendDetector, DoppelzahlungDetector, AusgebliebenDetector, NeuDetector,
                 BeendetDetector, GeschaeftlichDetector, UnklarDetector)

    def __init__(self, run: AnalysisRun, akten: Sequence[AkteRecord] = (),
                 decisions: Mapping[str, str | tuple[str, str | None]] | None = None):
        self.run = run
        self.akten = tuple(akten)
        self.decisions = {k: (v if isinstance(v, str) else v[0]) for k, v in (decisions or {}).items()}

    def findings(self) -> list[Finding]:
        found: dict[str, Finding] = {}
        for detector in self.DETECTORS:
            for f in detector(self.run, self.akten).findings():
                if f.key in found:
                    raise AnalysisError(f"Auffälligkeit {f.key} doppelt ({detector.__name__})")
                found[f.key] = self._decided(f)
        return sorted(found.values(), key=lambda f: (f.decision is not None, -f.score, f.key))

    def _decided(self, finding: Finding) -> Finding:
        decision = next((self.decisions[k] for k in finding.keys if k in self.decisions), None)
        return dataclasses.replace(finding, decision=decision) if decision else finding
