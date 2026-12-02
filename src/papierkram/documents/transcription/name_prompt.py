"""Prompt and answer schema of the name classification call (ClaudeTranscriber.classify_names): one
small text request with excerpts only (NameQuestion) - never the document.

The answer is JSON (output_config.format): einordnung = familie | nicht_familie | unklar, vorname = the
listed first name it refers to. A three-way classification of a few lines: effort EFFORT ('low', the
claude-api skill: classification does well at low), MAX_TOKENS covers the short JSON plus thinking.
INPUT_TOKENS / OUTPUT_TOKENS: the size of one call for the cost estimate of a preview (system text,
up to NameExcerpts.MAX_EXCERPTS excerpts of NameExcerpts.MAX_CHARS characters, the frame; the answer
with thinking).

The call is pseudonymised like every text call (ClaudeTranscriber, documents/pseudonym): the listed first
names become [VORNAME-n], the family name [NACHNAME-n], other protected persons [PERSON-n]; a surname that is
not on any list stays readable - so the model still sees 'a listed first name next to another surname'. The
system text says so; the answer's vorname (a placeholder) is mapped back before parse()."""
from __future__ import annotations

import json

from .name_question import NameQuestion
from .name_verdict import NameVerdict

SYSTEM = """\
Du hilfst, das private Papierarchiv von Gunnar zu führen. Unterlagen seiner Familie bleiben auf seinem \
Rechner und gehen nicht an einen Dienst im Netz. In einem Schriftwechsel kommt ein Vorname vor, der auch \
der Vorname eines Familienmitglieds ist. Du bekommst nur Ausschnitte rund um diesen Namen, den Betreff \
und die Namen der Beteiligten – nicht den Schriftwechsel selbst.

Entscheide, ob mit dem Namen ein Mitglied von Gunnars Familie gemeint ist (Familienname siehe unten, \
wenn angegeben) oder jemand anderes – etwa ein Sachbearbeiter, ein Ansprechpartner einer Firma, ein \
Namensvetter mit anderem Nachnamen.
- familie: der Zusammenhang zeigt, dass ein Familienmitglied gemeint ist (z. B. als Patient, Kind, \
Versicherte, Schüler, Empfänger, mit dem Familiennamen oder als Gunnars Angehöriger).
- nicht_familie: der Zusammenhang zeigt klar jemand anderen (z. B. „Ihr Ansprechpartner Thomas Becker“, \
eine Signatur einer Firma, ein anderer Nachname).
- unklar: der Zusammenhang reicht nicht für eine sichere Entscheidung.
Im Zweifel: unklar. Antworte nur mit dem JSON nach dem Schema; vorname ist der aufgeführte Vorname, um \
den es geht.

Namen sind durch Platzhalter ersetzt: [VORNAME-n] ist ein Vorname aus der Familienliste (die aufgeführten \
Vornamen), [NACHNAME-n] der Familienname, [PERSON-n] eine andere Person, die Gunnar geschützt hat (auch \
Gunnar selbst); [FIRMA-n], [ORT-n], [MAIL-n], [NUMMER-n] und ähnliche stehen für Firmen, Orte, Adressen und \
Nummern. Ein Nachname im Klartext neben einem [VORNAME-n] ist NICHT der Familienname, sondern ein anderer \
(ein Namensvetter, ein Sachbearbeiter). Gib bei vorname den Platzhalter des aufgeführten Vornamens an."""


class NamePrompt:
    EFFORT = "low"
    MAX_TOKENS = 4_000
    INPUT_TOKENS = 1_600
    OUTPUT_TOKENS = 400

    @staticmethod
    def system_text() -> str:
        return SYSTEM

    @staticmethod
    def user_text(question: NameQuestion) -> str:
        family = question.family_name or "(nicht angegeben)"
        lines = [f"Aufgeführte Vornamen der Familie: {', '.join(question.first_names)}",
                 f"Familienname: {family}",
                 f"Betreff: {question.subject or '(ohne Betreff)'}",
                 f"Beteiligte: {', '.join(question.parties) or '(unbekannt)'}", "",
                 "Ausschnitte (je eine Fundstelle mit etwas Umgebung):"]
        for number, excerpt in enumerate(question.excerpts, 1):
            lines += ["", f"--- Ausschnitt {number} ---", excerpt]
        return "\n".join(lines)

    @staticmethod
    def schema() -> dict:
        return {"type": "object", "additionalProperties": False, "required": ["einordnung", "vorname"],
                "properties": {"einordnung": {"type": "string", "enum": list(NameVerdict.VALUES)},
                               "vorname": {"type": "string"}}}

    @staticmethod
    def parse(answer: str) -> tuple[str, str]:
        """(einordnung, vorname); ValueError for an answer that is not the schema"""
        data = json.loads(answer)
        verdict = data.get("einordnung") if isinstance(data, dict) else None
        if verdict not in NameVerdict.VALUES:
            raise ValueError(f"einordnung {verdict!r}")
        return verdict, str(data.get("vorname") or "")
