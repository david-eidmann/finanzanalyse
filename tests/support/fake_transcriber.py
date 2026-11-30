"""A Transcriber for tests of other packages: canned results per file name or sha256, records every
request, can raise a TranscriptionError for a file. No network, no key.

    fake = FakeTranscriber({"rechnung.pdf": FakeTranscriber.result(titel="Rechnung"),
                            "kaputt.pdf": TranscriptionRefusedError("kaputt.pdf: abgelehnt")})
    with mock.patch.object(TranscriberFactory, "create", return_value=fake):
        ...
    fake.requests  # the TranscriptionRequests in call order

A file with no entry gets FakeTranscriber.result() with its stem as title (default=None: raise
KeyError instead, to catch unexpected calls). A header-only request (request.extracted, a locally
read file) gets by default what ClaudeTranscriber returns for it: the local text with its notes.

Name classification (classify_names): fake.verdicts maps a listed first name (the first of
question.first_names) to a verdict string ('familie' | 'nicht_familie' | 'unklar'), a NameVerdict or an
exception to raise; a name without an entry gets fake.default_verdict (default 'unklar'). Every
question is recorded in fake.questions; an answer carries a small usage (cost > 0) as a real call."""
from __future__ import annotations

from datetime import date

from finanzanalyse.core.file_hash import FileHash
from finanzanalyse.documents.localtext.local_text_notes import LocalTextNotes
from finanzanalyse.documents.transcription.header_prompt import HeaderPrompt
from finanzanalyse.documents.transcription.name_question import NameQuestion
from finanzanalyse.documents.transcription.name_verdict import NameVerdict
from finanzanalyse.documents.transcription.transcriber import Transcriber
from finanzanalyse.documents.transcription.transcription_request import TranscriptionRequest
from finanzanalyse.documents.transcription.transcription_result import TranscriptionResult
from finanzanalyse.documents.transcription.transcription_usage import TranscriptionUsage

_UNSET = object()


class FakeTranscriber(Transcriber):
    def __init__(self, results: dict | None = None, default=_UNSET, source: str = "api",
                 model: str = "claude-sonnet-5-5"):
        self.results = dict(results or {})
        self.default = default
        self._source = source
        self._model = model
        self.requests: list[TranscriptionRequest] = []
        self.verdicts: dict = {}
        self.default_verdict = NameVerdict.UNCLEAR
        self.questions: list[NameQuestion] = []

    @property
    def source(self) -> str:
        return self._source

    @property
    def model(self) -> str:
        return self._model

    def transcribe(self, request: TranscriptionRequest) -> TranscriptionResult:
        self.requests.append(request)
        canned = self.results.get(request.file_name, _UNSET)
        if canned is _UNSET and request.path.is_file():
            canned = self.results.get(FileHash.sha256(request.path), _UNSET)
        if canned is _UNSET:
            if self.default is None:
                raise KeyError(f"FakeTranscriber: no result for {request.file_name}")
            canned = self.default if self.default is not _UNSET else self._default_result(request)
        if isinstance(canned, BaseException):
            raise canned
        return canned

    def classify_names(self, question: NameQuestion) -> NameVerdict:
        self.questions.append(question)
        first = question.first_names[0] if question.first_names else ""
        canned = self.verdicts.get(first, self.default_verdict)
        if isinstance(canned, BaseException):
            raise canned
        if isinstance(canned, NameVerdict):
            return canned
        return NameVerdict(canned, first, self.name_usage())

    def name_usage(self) -> TranscriptionUsage:
        """the usage of one invented classification call"""
        return TranscriptionUsage(self._model, 1200, 150)

    def _default_result(self, request: TranscriptionRequest) -> TranscriptionResult:
        model = (request.model or self._model) if self._source == "api" else ""
        if request.header_only:     # as ClaudeTranscriber: the transcript is the local text, the API fills the header
            extracted = request.extracted
            return self.result(titel=request.path.stem, kurzname=request.path.stem, quelle=self._source,
                               modell=model, prompt_version=HeaderPrompt.VERSION, seiten=None,
                               text=LocalTextNotes.body(HeaderPrompt.notes(extracted), extracted.text))
        return self.result(titel=request.path.stem, kurzname=request.path.stem, quelle=self._source,
                           modell=model, prompt_version=1 if self._source == "api" else 0)

    @staticmethod
    def result(**overrides) -> TranscriptionResult:
        """a plausible invented result; any field can be overridden"""
        values = dict(
            text="<!-- Seite 1 -->\n\nBeispielwerke GmbH\n\nRechnung Nr. R-0001\n\nBetrag: 12,34 €\n",
            datum=date(2026, 11, 14), absender="Beispielwerke GmbH", titel="Rechnung Beispiel",
            kurzname="Beispielwerke Rechnung", zusammenfassung="Eine erfundene Rechnung für Tests.",
            tags=("rechnung",), betrag_cent=1234, faellig=None, frist=None, frist_text="",
            handlungsbedarf="", referenzen=(("Rechnungsnummer", "R-0001"),), seiten=1, quelle="api",
            modell="claude-sonnet-5-5", prompt_version=1, input_tokens=1000, output_tokens=500)
        values.update(overrides)
        return TranscriptionResult(**values)
