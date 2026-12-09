"""Requête Mail typée, partagée par `mail.search`, `mail.show` et `mail.summarize` (ADR 0012).

Le cerveau REMPLIT cette structure ; le code la valide puis la traduit (requête Graph, ou
filtrage local pour la fausse source). Souple dans ce qu'elle exprime, bornée dans ce qu'elle
fait : lecture seule, champs connus.

Statut : modèle provisoire. Les champs exacts seront confirmés par le spike Graph
(spikes/graph_search) avant d'être branchés aux capacités.
"""

import unicodedata
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from kai.capabilities.mail.models import Email
from kai.core.dates import Past
from kai.core.safety import single_line

MAX_LIMIT = 200  # garde-fou d'une liste ; le résumé reste plafonné à 50 (ADR 0008)


class MailQuery(BaseModel):
    """Ce qu'Hamza taperait dans la barre de recherche d'Outlook, en champs typés."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    since: Past | None = Field(
        default=None, description="Mails reçus à partir de cette date (ISO 8601, avec fuseau)."
    )
    until: Past | None = Field(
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
    unread: bool | None = Field(
        default=None, description="true : seulement les non lus ; false : seulement les lus."
    )
    limit: int | None = Field(
        default=None,
        ge=1,
        le=MAX_LIMIT,
        description="Nombre maximal de mails, les plus récents d'abord (ex. « les 20 derniers »).",
    )

    @field_validator("sender", "subject")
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
    # Lu/non lu inconnu (None) : on ne peut pas affirmer que le mail correspond.
    return query.unread is None or mail.is_read is (not query.unread)


def apply_query(query: MailQuery, mails: list[Email]) -> list[Email]:
    """Filtre, trie du plus récent au plus ancien, puis applique `limit`."""
    found = sorted((m for m in mails if matches(query, m)), key=lambda m: m.received_at)
    found.reverse()
    return found[: query.limit] if query.limit else found
