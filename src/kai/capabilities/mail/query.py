"""Requête Mail typée et sélection partagée par `mail.show`, `mail.summarize` et `mail.ask`
(ADR 0012, révisé par l'ADR 0018).

Le cerveau REMPLIT cette structure ; le code la valide puis la traduit (requête Graph, ou
filtrage local pour la fausse source). Souple dans ce qu'elle exprime, bornée dans ce qu'elle
fait : lecture seule, champs connus.

Graph filtre les dates et le lu/non lu ; le texte est cherché par NOTRE code (`matches`),
sans accents ni casse, y compris dans le contenu : Graph y est sensible aux accents.
"""

import unicodedata
from typing import Annotated, ClassVar, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from kai.capabilities.mail.models import Email
from kai.core.contract import REF_PATTERN
from kai.core.dates import Past, UpperBound
from kai.core.safety import single_line

MAX_LIMIT = 200  # garde-fou d'une liste ; le résumé reste plafonné à 50 (ADR 0008)


class MailQuery(BaseModel):
    """Ce qu'Hamza taperait dans la barre de recherche d'Outlook, en champs typés."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    since: Past | None = Field(
        default=None, description="Mails reçus à partir de cette date (ISO 8601, avec fuseau)."
    )
    until: UpperBound | None = Field(
        default=None, description="Mails reçus avant cette date (ISO 8601, avec fuseau)."
    )
    sender: str | None = Field(
        default=None,
        alias="from",
        max_length=100,
        description="Mot à chercher dans l'expéditeur (nom ou adresse), ex. « SNCF », « Paul ».",
    )
    subject: str | None = Field(
        default=None, max_length=100, description="Mot à chercher dans l'objet, ex. « facture »."
    )
    text: str | None = Field(
        default=None,
        max_length=100,
        description="Mot à chercher N'IMPORTE OÙ (expéditeur, objet, contenu), ex. « Noël ». "
        "À préférer quand Hamza dit « lié à », « qui parle de », « à propos de », et en cas "
        "de doute entre from et subject (« le mail de sécurité » : expéditeur ou objet ?).",
    )
    unread: bool | None = Field(
        default=None, description="true : seulement les non lus ; false : seulement les lus."
    )
    limit: int | None = Field(
        default=None,
        ge=1,
        le=MAX_LIMIT,
        description="Nombre maximal de mails, les plus récents d'abord (ex. « les 20 derniers »).",
    )

    @field_validator("sender", "subject", "text")
    @classmethod
    def _clean_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = single_line(value)
        return cleaned or None

    @model_validator(mode="after")
    def _coherent_period(self) -> Self:
        if self.since and self.until and self.since >= self.until:
            raise ValueError("since doit précéder until")
        return self


# --- Filtrage local (fausse source, et recherche dans la session) ---------------------------
def fold(text: str) -> str:
    """Minuscules, sans accents : « Léa » ≈ « lea »."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def matches(query: MailQuery, mail: Email) -> bool:
    if query.since and mail.received_at < query.since:
        return False
    if query.until and mail.received_at >= query.until:
        return False
    if query.sender and fold(query.sender) not in fold(mail.sender):
        return False
    if query.subject and fold(query.subject) not in fold(mail.subject):
        return False
    if query.text and fold(query.text) not in fold(f"{mail.sender} {mail.subject} {mail.body}"):
        return False
    # Lu/non lu inconnu (None) : on ne peut pas affirmer que le mail correspond.
    return query.unread is None or mail.is_read is (not query.unread)


def has_text_filter(query: MailQuery) -> bool:
    return bool(query.sender or query.subject or query.text)


def apply_query(query: MailQuery, mails: list[Email]) -> list[Email]:
    """Filtre, trie du plus récent au plus ancien, puis applique `limit`."""
    found = sorted((m for m in mails if matches(query, m)), key=lambda m: m.received_at)
    found.reverse()
    return found[: query.limit] if query.limit else found


def describe(query: MailQuery) -> str:
    """La requête COMPRISE, en clair, affichée par le code : une mauvaise interprétation
    du cerveau (mauvaise date, mauvais expéditeur) se voit tout de suite."""
    parts: list[str] = []
    if query.sender:
        parts.append(f"de « {query.sender} »")
    if query.subject:
        parts.append(f"objet contenant « {query.subject} »")
    if query.text:
        parts.append(f"parlant de « {query.text} »")
    if query.unread is not None:
        parts.append("non lus" if query.unread else "déjà lus")
    if query.since:
        parts.append(f"depuis le {query.since:%d/%m/%Y à %H:%M}")
    if query.until:
        parts.append(f"jusqu'au {query.until:%d/%m/%Y à %H:%M}")
    if query.limit:
        parts.append(f"les {query.limit} plus récents")
    return "Mails " + (", ".join(parts) if parts else "les plus récents")


# --- Entrée de mail.summarize : une requête, ou des identifiants déjà affichés ---------------
SessionRef = Annotated[str, StringConstraints(pattern=REF_PATTERN)]


class MailSelection(MailQuery):
    """Désigner des mails : des identifiants de session OU une requête (ADR 0018). Une seule
    définition, partagée par toutes les capacités Mail, présentes et futures (actions)."""

    # Champs qui ne font pas partie de la requête (exclus du contrôle « refs OU requête »).
    NON_QUERY_FIELDS: ClassVar[frozenset[str]] = frozenset({"refs"})

    refs: list[SessionRef] | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="Identifiants de mails déjà affichés (m1, m2…). Exclusif avec les autres "
        "champs : soit des identifiants, soit une requête.",
    )

    @model_validator(mode="after")
    def _refs_or_query(self) -> Self:
        query_fields = self.model_dump(exclude=set(self.NON_QUERY_FIELDS), exclude_none=True)
        if self.refs and query_fields:
            raise ValueError("donner soit des identifiants (refs), soit une requête, pas les deux")
        return self

    def as_query(self) -> MailQuery:
        return MailQuery.model_validate(
            self.model_dump(exclude=set(self.NON_QUERY_FIELDS), by_alias=True)
        )


class MailShowInput(MailSelection):
    """Entrée de `mail.show` : la sélection seule."""


class MailSummarizeInput(MailSelection):
    """Entrée de `mail.summarize` : la sélection seule."""


# --- Entrée de mail.ask : les mêmes mails + la question d'Hamza (ADR 0017) ---------------
class MailAskInput(MailSelection):
    NON_QUERY_FIELDS: ClassVar[frozenset[str]] = frozenset({"refs", "question"})

    question: str = Field(
        min_length=3,
        max_length=300,
        description="La question d'Hamza, telle qu'il l'a posée (ex. « qu'est-ce que Léa me "
        "demande exactement ? »).",
    )
