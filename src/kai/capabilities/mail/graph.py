"""Format d'un message Microsoft Graph (sous-ensemble utile), ADR 0003.

La fausse source et la future source Graph produisent toutes deux ce format, puis passent par
la même étape de préparation (`preprocess.py`) : le code testé sur de faux mails est celui qui
traitera les vrais.
Référence : https://learn.microsoft.com/graph/api/resources/message
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# Les noms de champs en camelCase sont ceux de l'API Graph.
class GraphEmailAddress(BaseModel):
    name: str | None = None
    address: str | None = None


class GraphRecipient(BaseModel):
    emailAddress: GraphEmailAddress


class GraphBody(BaseModel):
    contentType: Literal["html", "text"]
    content: str


class GraphMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    subject: str | None = None
    sender: GraphRecipient | None = Field(default=None, alias="from")
    receivedDateTime: datetime
    body: GraphBody
    isRead: bool | None = None
    conversationId: str | None = None  # fil de la conversation (ADR 0020)
    toRecipients: list[GraphRecipient] = Field(default_factory=list)
