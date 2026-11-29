"""The real LocalTranscriber (offline), recording its requests like FakeTranscriber does."""
from finanzanalyse.documents.transcription.local_transcriber import LocalTranscriber


class RecordingLocalTranscriber(LocalTranscriber):
    def __init__(self):
        super().__init__()
        self.requests = []

    def transcribe(self, request):
        self.requests.append(request)
        return super().transcribe(request)
