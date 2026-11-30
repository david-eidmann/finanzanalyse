"""Transcription: one document file -> full Markdown transcript + metadata (TranscriptionResult),
through the Claude API (ClaudeTranscriber) or the local text layer only (LocalTranscriber).
TranscriberFactory.create is the one seam callers and tests use. Kept light: nothing is imported
here (the anthropic SDK and pdfplumber are loaded only when needed)."""
