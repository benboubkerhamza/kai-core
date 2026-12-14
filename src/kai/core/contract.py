"""Contrat d'une capacité (ADR 0005).

Toute capacité de Kai — simple fonction ou sous-agent — respecte ce contrat.
Règle de typage : enums pour ce qui est stable ou sensible, `str` validé pour ce qui grandit.
"""

import types
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, StrEnum
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Union, get_args, get_origin

from pydantic import BaseModel, ConfigDict, GetCoreSchemaHandler, SerializeAsAny
from pydantic_core import core_schema

if TYPE_CHECKING:
    from kai.core.objects import ObjectStore


class Nature(StrEnum):
    """Ce qu'il y a derrière une capacité. Stable : deux valeurs pour toujours."""

    FUNCTION = "function"
    SUBAGENT = "subagent"


class Permission(StrEnum):
    """Vocabulaire contrôlé des droits. En ajouter un = revue de sécurité."""

    MAIL_READ = "mail:read"
    # Écriture dans la boîte (ADR 0015, 0016, 0019). Aucune capacité réelle ne la porte
    # encore : elle exigera l'application Microsoft séparée « kai-write ».
    MAIL_WRITE = "mail:write"
    # Agenda en lecture seule (ADR 0023). Revue : lecture, aucun effet.
    CALENDAR_READ = "calendar:read"


# Droits qui modifient quelque chose : réservés aux `ActionCapability` (ADR 0016, Q4).
WRITE_PERMISSIONS: frozenset[Permission] = frozenset({Permission.MAIL_WRITE})


class ErrorCode(StrEnum):
    """Erreurs qu'une capacité peut signaler. Le cerveau de Kai ne voit que ces codes,
    jamais un message d'erreur venu de l'extérieur."""

    AUTH_EXPIRED = "auth_expired"
    SOURCE_UNAVAILABLE = "source_unavailable"
    INVALID_PARAMS = "invalid_params"
    LLM_UNAVAILABLE = "llm_unavailable"
    INTERNAL_ERROR = "internal_error"
    NOT_FOUND = "not_found"  # identifiant inconnu ou expiré (ADR 0010)
    NOT_ALLOWED = "not_allowed"  # refusé par la politique du cœur (ADR 0016)
    UNSAFE_CONTENT = "unsafe_content"  # contenu bloqué par une vérification du code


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


class View(BaseModel):
    """Une VUE pour l'interface graphique (ADR 0025) : les DONNÉES de ce qu'il faut montrer,
    construites par le CODE (une liste de mails, un brouillon, une semaine d'agenda…). La
    page décide de la façon de les dessiner.

    Chaque domaine définit ses vues (sous-classes, avec `type` fixé par un `Literal`) ; le
    cœur ne les connaît pas. Comme `display`, une vue peut contenir du texte NON FIABLE (un
    mail) : elle n'est jamais transmise au cerveau, et la page l'affiche toujours comme du
    texte, jamais comme du HTML.
    """

    model_config = ConfigDict(frozen=True)

    type: str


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
    # Ce que lit un AGENT de domaine (ADR 0021) quand ce n'est pas `display` (ex. des mails
    # chargés sans être affichés). Jamais transmis au cerveau, comme `display`.
    agent_view: str | None = None
    # Objets de session que l'agent a lus SANS qu'Hamza les voie : le cœur vérifie que la
    # réponse de l'agent les cite (ADR 0021, révision : « aucun mail oublié »).
    unseen_refs: tuple[str, ...] = ()
    # Vue pour l'interface graphique (ADR 0025) ; le terminal se contente de `display`.
    view: SerializeAsAny[View] | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


class BaseCapability[InT: BaseModel](ABC):
    """Tronc commun des capacités : ce que le registre et le cerveau en connaissent.

    Attributs de classe à définir par chaque capacité :
    - `name`        : identifiant `domaine.action` (ex. "mail.summarize"), unique.
    - `description` : lue par le cerveau pour choisir la capacité — c'est du prompt.
    - `nature`      : fonction ou sous-agent.
    - `permissions` : droits déclarés, ensemble figé. Lus par la politique du cœur.
    - `input_model` : modèle Pydantic des paramètres. Sert à valider ce que produit le LLM
                      et à générer le schéma JSON qu'on lui présente.
    """

    name: ClassVar[str]
    description: ClassVar[str]
    nature: ClassVar[Nature]
    permissions: ClassVar[frozenset[Permission]]
    input_model: type[InT]


class Capability[InT: BaseModel](BaseCapability[InT]):
    """Une capacité de LECTURE : `run` agit tout de suite, sans rien modifier.

    `run` ne doit JAMAIS lever d'exception : en cas d'échec, renvoyer un `CapabilityResult`
    avec un `ErrorCode`.
    """

    @abstractmethod
    def run(self, params: InT) -> CapabilityResult: ...


# --- Actions (ADR 0015) ------------------------------------------------------------------
@dataclass(frozen=True)
class ActionContext:
    """Ce que le cœur prête à une action pour un appel : la table d'objets (pour résoudre
    les identifiants) et l'heure. Passé à chaque appel plutôt qu'au constructeur."""

    objects: ObjectStore
    now: datetime
    # Derniers messages d'Hamza (fiables : c'est lui) à qui agit : une capacité peut s'en
    # servir pour vérifier qu'un lien ou une adresse vient bien de lui (ADR 0020, 0021).
    user_messages: tuple[str, ...] = ()


class Proposal(BaseModel):
    """Une action préparée, SANS aucun effet.

    - `preview` : aperçu rendu par le CODE de la capacité, montré à Hamza seulement (jamais
      au cerveau) ; ce qui est confirmé est exactement ce qui s'exécute.
    - `targets` : identifiants de session touchés, résolus par le code.
    - `count`   : nombre d'objets touchés (la politique s'en sert).
    - `touches_suspicious` : vrai si une cible est un mail marqué suspect.
    - `payload` : données opaques pour `execute` (objets résolus, contenu à écrire).
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    preview: str
    targets: tuple[Ref, ...] = ()
    count: int
    touches_suspicious: bool = False
    payload: Any = None
    view: SerializeAsAny[View] | None = None  # l'aperçu, pour l'interface graphique


@dataclass(frozen=True)
class ActionOutcome:
    """Résultat d'une exécution : ce qui s'affiche, et de quoi la défaire (None si rien)."""

    result: CapabilityResult
    undo_record: Any = None


class ActionCapability[InT: BaseModel](BaseCapability[InT]):
    """Une capacité qui MODIFIE quelque chose (ADR 0015, contrat B).

    - `propose` prépare l'action sans effet. Il renvoie une `Proposal`, ou un
      `CapabilityResult` quand il n'y a rien à proposer : une erreur, ou une information
      pour Hamza (« plusieurs contacts trouvés : lequel ? »).
    - `execute` agit. Il n'est appelé QUE par le cœur, après la politique (et la
      confirmation d'Hamza si elle l'exige) ; jamais par une autre capacité ni par un LLM.
    - `undo` défait une exécution grâce à son enregistrement ; une capacité qui ne sait pas
      se défaire déclare `irreversible = True` (le registre vérifie l'un ou l'autre).
    - `visible_to_others` : l'action a un effet chez quelqu'un d'autre (envoi, réponse).

    Ces deux déclarations sont des attributs de CLASSE, lus par la politique du cœur : la
    capacité décrit ce qu'elle fait, le cœur décide du niveau de confirmation.
    Aucune de ces méthodes ne doit lever d'exception.
    """

    irreversible: ClassVar[bool] = False
    visible_to_others: ClassVar[bool] = False
    # Crée seulement un objet privé, sans toucher à l'existant (un brouillon) : même un agent
    # contaminé peut l'exécuter sans confirmation (ADR 0021, Q6).
    creates_only: ClassVar[bool] = False

    @abstractmethod
    def propose(self, params: InT, ctx: ActionContext) -> Proposal | CapabilityResult: ...

    @abstractmethod
    def execute(self, proposal: Proposal, ctx: ActionContext) -> ActionOutcome: ...

    def undo(self, record: Any, ctx: ActionContext) -> CapabilityResult:
        """À redéfinir par toute action réversible."""
        raise NotImplementedError
