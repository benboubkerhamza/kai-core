"""Vues du domaine mail pour l'interface graphique (ADR 0025).

Des DONNÉES construites par le code ; la page les dessine. Les textes (expéditeur, objet,
corps) sont NON FIABLES : la page les affiche toujours comme du texte.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from kai.core.contract import View


class MailCard(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    sender: str
    subject: str
    received_at: datetime
    body: str | None = None  # None dans une liste ; le corps seulement quand on l'ouvre
    unread: bool | None = None
    to_handle: bool | None = None
    suspicious: bool | None = None


class MailsView(View):
    """Des mails : en entier (1 à 5) ou en liste (au-delà), règle de l'ADR 0018."""

    type: Literal["mails"] = "mails"
    title: str
    cards: list[MailCard]
    full: bool
    truncated: bool = False


class DraftView(View):
    """Un brouillon : proposé (en attente de confirmation) ou créé dans Outlook."""

    type: Literal["draft"] = "draft"
    status: Literal["proposed", "created"]
    to: str
    subject: str
    body: str
    reply_to: str | None = None
    warnings: list[str] = Field(default_factory=list)


class ContactCard(BaseModel):
    model_config = ConfigDict(frozen=True)

    ref: str
    name: str
    address: str
    last_sent: datetime


class ContactsView(View):
    """Plusieurs personnes correspondent : Hamza choisit (D30)."""

    type: Literal["contacts"] = "contacts"
    title: str
    candidates: list[ContactCard]
