"""Registre des capacités.

Ajouter une capacité ne modifie jamais le cœur (critère de succès n°3 de la vision).
"""

import re
from collections.abc import Iterator
from typing import Any

from kai.core.contract import WRITE_PERMISSIONS, ActionCapability, BaseCapability, Capability

NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


class RegistryError(Exception):
    """Capacité mal déclarée : erreur de programmation, détectée au démarrage."""


class CapabilityRegistry:
    def __init__(self) -> None:
        self._capabilities: dict[str, BaseCapability[Any]] = {}

    def register(self, capability: BaseCapability[Any]) -> None:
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
        self._check_rights(capability)
        self._capabilities[name] = capability

    @staticmethod
    def _check_rights(capability: BaseCapability[Any]) -> None:
        """ADR 0016, Q4 : les droits déclarés correspondent à la forme de la capacité."""
        name = capability.name
        writes = bool(capability.permissions & WRITE_PERMISSIONS)
        if isinstance(capability, ActionCapability):
            if not writes:
                raise RegistryError(f"{name!r} : une action doit déclarer un droit d'écriture")
            if not capability.irreversible and type(capability).undo is ActionCapability.undo:
                raise RegistryError(
                    f"{name!r} : une action réversible doit savoir s'annuler (undo), "
                    "sinon déclarer irreversible = True"
                )
        elif isinstance(capability, Capability):
            if writes:
                raise RegistryError(f"{name!r} : une lecture ne peut pas déclarer d'écriture")
        else:
            raise RegistryError(f"{name!r} : ni lecture (Capability) ni action")

    def get(self, name: str) -> BaseCapability[Any] | None:
        return self._capabilities.get(name)

    def names(self) -> list[str]:
        return list(self._capabilities)

    def __iter__(self) -> Iterator[BaseCapability[Any]]:
        return iter(self._capabilities.values())

    def __len__(self) -> int:
        return len(self._capabilities)
