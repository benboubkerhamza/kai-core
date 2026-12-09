"""Contrat d'une capacité (ADR 0005).

Toute capacité de Kai — simple fonction ou sous-agent — respecte ce contrat.
Règle de typage : enums pour ce qui est stable ou sensible, `str` validé pour ce qui grandit.
"""

import types
from abc import ABC, abstractmethod
from datetime import date, datetime
from enum import Enum, StrEnum
from typing import Any, ClassVar, Literal, Union, get_args, get_origin

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler
from pydantic_core import core_schema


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
    NOT_FOUND = "not_found"  # identifiant inconnu ou expiré (ADR 0010)


# --- Faits sûrs (règle 2 de CLAUDE.md, ADR 0005) -------------------------------------
# Format des identifiants de session (ADR 0010) : 1 à 3 lettres puis un numéro (m1, e12).
REF_PATTERN = r"^[a-z]{1,3}[1-9][0-9]{0,5}$"


class Ref(str):
    """Identifiant de session (`m4`) : un texte au format strict, créé par le code.

    Seul texte admis dans des faits sûrs : son format (quelques lettres et chiffres) ne
    peut porter aucune instruction. Validé à chaque création.
    """

    __slots__ = ()

    @classmethod
    def __get_pydantic_core_schema__(
        cls, source: Any, handler: GetCoreSchemaHandler
    ) -> core_schema.CoreSchema:
        return core_schema.no_info_after_validator_function(
            cls, core_schema.str_schema(pattern=REF_PATTERN)
        )


_SAFE_SCALARS: tuple[type, ...] = (bool, int, float, date, datetime)
_SAFE_CONTAINERS = (list, tuple, frozenset, set)


def _is_safe(annotation: Any) -> bool:
    """Un type est sûr s'il ne peut PAS transporter de texte libre (donc d'instruction)."""
    if annotation is type(None):
        return True
    if isinstance(annotation, type):
        if issubclass(annotation, Enum):  # valeurs fixées par le code
            return True
        if issubclass(annotation, (SafeFacts, Ref)):
            return True
        if issubclass(annotation, str):  # le texte libre est exactement ce qu'on interdit
            return False
        return issubclass(annotation, _SAFE_SCALARS)
    origin = get_origin(annotation)
    if origin is Literal:  # littéraux écrits dans le code
        return True
    if origin in (Union, types.UnionType) or origin in _SAFE_CONTAINERS:
        return all(_is_safe(arg) for arg in get_args(annotation) if arg is not Ellipsis)
    return False


class SafeFacts(BaseModel):
    """Base des `facts` : SEULS des types incapables de porter du texte libre.

    Vérifié à la DÉFINITION de la classe : une capacité qui déclare un champ `str` (sujet,
    nom d'expéditeur…) échoue dès l'import, avant d'avoir pu contaminer le cerveau.
    Autorisés : bool, int, float, date, datetime, enums, Literal, None, `Ref`, conteneurs
    et SafeFacts imbriqués de ces types.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        for name, field in cls.model_fields.items():
            if not _is_safe(field.annotation):
                raise TypeError(
                    f"{cls.__name__}.{name} : type {field.annotation!r} interdit dans des "
                    "faits remontés au cerveau (texte libre possible)."
                )


class CapabilityResult(BaseModel):
    """Résultat d'une capacité, renvoyé au CODE (jamais directement au cerveau).

    - `display` : texte pour Hamza UNIQUEMENT. Peut être contaminé par du contenu non fiable,
      donc il n'est jamais transmis au cerveau de Kai.
    - `facts`   : données aux types sûrs que le cerveau peut lire (`SafeFacts`).
      Vide dans le MVP.
    - `error`   : code d'erreur typé, ou None si succès.
    """

    model_config = ConfigDict(frozen=True)

    display: str
    facts: SafeFacts | None = None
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
