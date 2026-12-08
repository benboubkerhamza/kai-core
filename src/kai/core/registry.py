"""Registre des capacités.

Ajouter une capacité ne modifie jamais le cœur (critère de succès n°3 de la vision).
"""

import re
from collections.abc import Iterator
from typing import Any

from kai.core.contract import Capability

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


class RegistryError(Exception):
    """Capacité mal déclarée : erreur de programmation, détectée au démarrage."""


class CapabilityRegistry:
    def __init__(self) -> None:
        self._capabilities: dict[str, Capability[Any]] = {}

    def register(self, capability: Capability[Any]) -> None:
        name = capability.name
        if not NAME_PATTERN.match(name):
            raise RegistryError(f"nom invalide {name!r} : format attendu 'domaine.action'")
        if name in self._capabilities:
            raise RegistryError(f"capacité déjà enregistrée : {name!r}")
        if not capability.description.strip():
            raise RegistryError(
                f"{name!r} : description vide (le cerveau en a besoin pour choisir)"
            )
        if not isinstance(capability.permissions, frozenset):
            raise RegistryError(f"{name!r} : permissions doit être un frozenset")
        self._capabilities[name] = capability

    def get(self, name: str) -> Capability[Any] | None:
        return self._capabilities.get(name)

    def names(self) -> list[str]:
        return list(self._capabilities)

    def __iter__(self) -> Iterator[Capability[Any]]:
        return iter(self._capabilities.values())

    def __len__(self) -> int:
        return len(self._capabilities)
