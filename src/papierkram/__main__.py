"""'python -m papierkram ...' runs the command papierkram (also without the installed papierkram.exe)."""
import sys

from .cli.main import main

sys.exit(main())
