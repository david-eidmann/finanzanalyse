"""Finds the Fehlliste providers of all modules: <module>/missing_providers.py with
PROVIDERS = ["package.module:Class", ...] (same idea as cli_commands.py, docs/modules.md)."""
from __future__ import annotations

import importlib
import importlib.util
import pkgutil

from ..core.errors import FinanzError
from .missing_provider import MissingProvider


class MissingProviderDiscovery:
    MANIFEST = "missing_providers"

    def __init__(self, package_name: str = "finanzanalyse"):
        self.package_name = package_name

    def providers(self) -> list[MissingProvider]:
        package = importlib.import_module(self.package_name)
        result = []
        for info in sorted(pkgutil.iter_modules(package.__path__), key=lambda i: i.name):
            if not info.ispkg:
                continue
            name = f"{self.package_name}.{info.name}.{self.MANIFEST}"
            if importlib.util.find_spec(name) is None:
                continue
            for target in getattr(importlib.import_module(name), "PROVIDERS", []):
                result.append(self._load(name, target))
        return result

    @staticmethod
    def _load(manifest: str, target: str) -> MissingProvider:
        module_name, _, class_name = target.partition(":")
        try:
            cls = getattr(importlib.import_module(module_name), class_name)
        except (ImportError, AttributeError) as e:
            raise FinanzError(f"{manifest}: Fehllisten-Quelle {target!r} nicht ladbar ({e})") from e
        provider = cls()
        if not isinstance(provider, MissingProvider):
            raise FinanzError(f"{manifest}: {target!r} ist keine MissingProvider-Unterklasse")
        return provider
