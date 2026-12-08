"""Contrat d'une capacité (ADR 0005).

Toute capacité de Kai — simple fonction ou sous-agent — respecte ce contrat.
Règle de typage : enums pour ce qui est stable ou sensible, `str` validé pour ce qui grandit.
"""

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class Nature(StrEnum):
    """Ce qu'il y a derrière une capacité. Stable : deux valeurs pour toujours."""

    FUNCTION = "function"
    SUBAGENT = "subagent"


class Permission(StrEnum):
    """Vocabulaire contrôlé des droits. En ajouter un = revue de sécurité."""

    MAIL_READ = "mail:read"


class ErrorCode(StrEnum):
    """Erreurs qu'une capacité peut signaler. Le cerveau de Kai ne voit que ces codes,
    jamais un message d'erreur venu de l'extérieur."""

    AUTH_EXPIRED = "auth_expired"
    SOURCE_UNAVAILABLE = "source_unavailable"
    INVALID_PARAMS = "invalid_params"
    LLM_UNAVAILABLE = "llm_unavailable"
    INTERNAL_ERROR = "internal_error"


class CapabilityResult(BaseModel):
    """Résultat d'une capacité, renvoyé au CODE (jamais directement au cerveau).

    - `display` : texte pour Hamza UNIQUEMENT. Peut être contaminé par du contenu non fiable,
      donc il n'est jamais transmis au cerveau de Kai.
    - `facts`   : données aux types sûrs (int, bool, enums…) que le cerveau peut lire.
      Vide dans le MVP.
    - `error`   : code d'erreur typé, ou None si succès.
    """

    model_config = ConfigDict(frozen=True)

    display: str
    facts: BaseModel | None = None
    error: ErrorCode | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class Capability[InT: BaseModel](ABC):
    """Une capacité de Kai.

    Attributs de classe à définir par chaque capacité :
    - `name`        : identifiant `domaine.action` (ex. "mail.summarize"), unique.
    - `description` : lue par le cerveau pour choisir la capacité — c'est du prompt.
    - `nature`      : fonction ou sous-agent.
    - `permissions` : droits déclarés, ensemble figé.
    - `input_model` : modèle Pydantic des paramètres. Sert à valider ce que produit le LLM
                      et à générer le schéma JSON qu'on lui présente.

    `run` ne doit JAMAIS lever d'exception : en cas d'échec, renvoyer un `CapabilityResult`
    avec un `ErrorCode`.
    """

    name: ClassVar[str]
    description: ClassVar[str]
    nature: ClassVar[Nature]
    permissions: ClassVar[frozenset[Permission]]
    input_model: type[InT]

    @abstractmethod
    def run(self, params: InT) -> CapabilityResult: ...
