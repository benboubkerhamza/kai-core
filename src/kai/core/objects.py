"""Table des objets de la session (ADR 0010, patron CaMeL « variables symboliques »).

Chaque objet affiché à Hamza (un mail, demain un évènement) reçoit un identifiant court
créé par le CODE (`m1`, `m2`…). Le cerveau de Kai ne manipule que ces identifiants et les
faits sûrs (`SafeFacts`) ; l'objet lui-même (`payload`) ne quitte jamais cette table, sauf
vers le code d'une capacité qui le résout.

Le cœur ne connaît pas les mails : `payload` est opaque pour lui.
"""

import re
from dataclasses import dataclass
from typing import Any

from kai.core.contract import SafeFacts

_PREFIX = re.compile(r"^[a-z]{1,3}$")
BRAIN_VIEW_LIMIT = 50


@dataclass(frozen=True)
class SessionObject:
    ref: str
    kind: str
    payload: Any  # JAMAIS montré au cerveau
    facts: SafeFacts


class ObjectStore:
    def __init__(self, brain_view_limit: int = BRAIN_VIEW_LIMIT) -> None:
        self._objects: dict[str, SessionObject] = {}
        self._by_key: dict[tuple[str, str], str] = {}
        self._kind_of_prefix: dict[str, str] = {}
        self._counters: dict[str, int] = {}
        self._brain_view_limit = brain_view_limit
        self._displayed: tuple[str, ...] = ()

    # « Le deuxième » : position dans la DERNIÈRE liste affichée par le code. C'est le code
    # qui possède l'ordre d'affichage, jamais un LLM qui compte (bug « le deuxième »,
    # évaluation de l'agent, cas S5).
    def set_displayed(self, refs: list[str]) -> None:
        self._displayed = tuple(refs)

    def at_position(self, position: int) -> str | None:
        if 1 <= position <= len(self._displayed):
            return self._displayed[position - 1]
        return None

    def register(self, *, kind: str, prefix: str, key: str, payload: Any, facts: SafeFacts) -> str:
        """Enregistre un objet et renvoie son identifiant.

        `key` identifie l'objet dans sa source (ex. identifiant Graph) : un même objet garde
        le même identifiant toute la session ; ses faits sont mis à jour.
        """
        if not _PREFIX.match(prefix):
            raise ValueError(f"préfixe invalide : {prefix!r}")
        owner = self._kind_of_prefix.setdefault(prefix, kind)
        if owner != kind:
            raise ValueError(f"préfixe {prefix!r} déjà utilisé par le type {owner!r}")

        ref = self._by_key.get((kind, key))
        if ref is None:
            self._counters[prefix] = self._counters.get(prefix, 0) + 1
            ref = f"{prefix}{self._counters[prefix]}"
            self._by_key[(kind, key)] = ref
        self._objects[ref] = SessionObject(ref, kind, payload, facts)
        return ref

    def get(self, ref: str) -> SessionObject | None:
        return self._objects.get(ref)

    def by_key(self, kind: str, key: str) -> SessionObject | None:
        ref = self._by_key.get((kind, key))
        return self._objects.get(ref) if ref else None

    def of_kind(self, kind: str) -> list[SessionObject]:
        return [o for o in self._objects.values() if o.kind == kind]

    def __len__(self) -> int:
        return len(self._objects)

    def brain_view(self) -> str:
        """Ce que le cerveau voit : identifiant, type et faits sûrs. Jamais `payload`."""
        recent = list(self._objects.values())[-self._brain_view_limit :]
        return "\n".join(f"{o.ref} : {o.kind} {o.facts.model_dump_json()}" for o in recent)
