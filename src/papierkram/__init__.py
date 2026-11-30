"""Papierkram: Gunnars Archiv für allen Papierkram (Post, Dokumente, Akten, Konten). Architektur: docs/architecture.md."""
import logging

__version__ = "0.1.0"

# library convention: silent unless the CLI (core.log_setup.LogSetup) configures handlers
logging.getLogger(__name__).addHandler(logging.NullHandler())
