"""The Message Batches API (half price, answer later, at most 24 h) as one seam for every paid call of the
documents module: ClaudeTranscriber._call asks a BatchGate first (documents/transcription/claude_transcriber.py).
General - nothing scan-specific; the scan run builds it in documents/scan/scan_batch.py. Kept light: the
classes are imported from their own files."""
