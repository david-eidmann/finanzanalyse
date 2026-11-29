"""The exception hierarchy of the whole package.

Deliberate exception to "one class per file": these are tiny marker classes that belong
together. Every error a user can cause or fix derives from FinanzError; its message is German
and shown to Gunnar as is by the CLI (no traceback). Anything else is a bug and gets a traceback.
"""


class FinanzError(Exception):
    """an expected failure with a German, user-facing message"""


class ConfigError(FinanzError):
    """settings.toml is invalid"""


class TomlValueError(ConfigError):
    """a value cannot be written as TOML (unsupported type, a lone surrogate in a text)"""


class DataDirError(FinanzError):
    """the data directory is missing or not initialised"""


class MoneyParseError(FinanzError, ValueError):
    """an amount text could not be parsed"""


class MigrationError(FinanzError):
    """the migration files or the recorded schema state are inconsistent"""


class ArchiveError(FinanzError):
    """an archive file is missing or does not match its hash"""


class BackupError(FinanzError):
    """a backup, verification or restore failed"""


class CommandNotImplemented(FinanzError):
    """a registered command whose module or class does not exist yet"""


class ModuleBroken(FinanzError):
    """a module exists but cannot be loaded (half-written, syntax error, failing import)"""


class BackupKeyError(BackupError):
    """the backup key is missing, invalid or does not match the cloud target"""
