"""The plan of the open marks as Gunnar and the agent read it ('scan anmerkungen plan', 'anwenden' without --ja):
the steps in order with their commands, the conflicts, the marks for the agent, the 'ok' marks."""
from __future__ import annotations

from .annotation_plan import AnnotationPlan
from .annotation_targets import AnnotationTargets


class AnnotationPlanView:
    def __init__(self, plan: AnnotationPlan, targets: AnnotationTargets):
        self.plan = plan
        self.targets = targets

    def lines(self) -> list[str]:
        p = self.plan
        lines = []
        if p.steps:
            lines.append(f"Schritte in dieser Reihenfolge ({len(p.commands)} Befehl(e)):")
            lines += [f"  {i}. {s.line()}" for i, s in enumerate(p.steps, 1)]
        if p.conflicts:
            lines.append(f"Konflikte ({len(p.conflicts)}) - nichts davon wird angewandt, bitte klären "
                         "('scan anmerkungen erledigt <Kennung> --verworfen' für die falsche):")
            lines += [f"  Seite {c['seite']}: {c['grund']} ({', '.join(c['kennungen'])})" for c in p.conflicts]
        if p.for_agent:
            lines.append(f"Für den Agenten ({len(p.for_agent)}) - nicht mechanisch, danach mit "
                         "'scan anmerkungen erledigt' abhaken:")
            lines += [f"  {self.targets.line(a)}" for a in p.for_agent]
        if p.checked:
            lines.append(f"Geprüft, stimmt so ({len(p.checked)}): {', '.join(a.id for a in p.checked)} "
                         "- 'anwenden' hakt sie ab")
        if not lines:
            lines.append("Keine offenen Anmerkungen.")
        return lines

    def to_dict(self) -> dict:
        return self.plan.to_dict(self.targets.describe)
