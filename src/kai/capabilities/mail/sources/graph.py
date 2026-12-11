"""Source de mails réelle : la boîte de réception de test via Microsoft Graph (ADR 0003).

Les messages passent par la même préparation (`email_from_graph`) que les fixtures : le code
évalué sur de faux mails est celui qui traite les vrais.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from kai.capabilities.mail.graph import GraphMessage, GraphRecipient
from kai.capabilities.mail.models import Contact, Email, MailAuthError, MailSourceError
from kai.capabilities.mail.preprocess import email_from_graph
from kai.capabilities.mail.query import MailQuery, has_text_filter, matches

logger = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"
SELECT = "id,subject,from,receivedDateTime,body,isRead,conversationId"
THREAD_MAX = 20  # mails d'un fil lus au plus (ADR 0021)
SENT_MAX = 100  # mails envoyés parcourus pour les contacts (D30)
PAGE_SIZE = 50
# Garde-fou : au-delà, on arrête de paginer. La capacité ne résume de toute façon que les
# 50 plus récents (ADR 0008) ; le décompte des mails écartés est alors un minimum.
MAX_FETCH = 500

Fetch = Callable[[str, str], dict[str, Any]]  # (url, jeton) -> JSON
TokenProvider = Callable[[], str]


def http_get_json(url: str, token: str) -> dict[str, Any]:
    request = urllib.request.Request(  # noqa: S310 (URL vérifiée : toujours sous GRAPH)
        url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise MailAuthError("Graph a refusé le jeton") from exc
        raise MailSourceError(f"Graph a répondu HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise MailSourceError("Graph injoignable ou réponse illisible") from exc
    if not isinstance(data, dict):
        raise MailSourceError("réponse Graph inattendue")
    return data


# Graph exige que la propriété triée apparaisse dans le filtre : sans date de début, on
# filtre depuis une date très ancienne plutôt que de risquer un refus.
_EPOCH = datetime(1900, 1, 1, tzinfo=UTC)


def _utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_filter(query: MailQuery) -> str:
    """Ce que Graph filtre lui-même : dates et lu/non lu. Le TEXTE (expéditeur, objet,
    contenu) est cherché par notre code (`matches`), parce que `contains` de Graph est
    sensible aux accents (« noel » ne trouve pas « Noël » : constaté à l'usage) et ne
    cherche pas dans le corps.

    Conséquence de sécurité : aucune valeur écrite par le LLM n'entre dans la requête
    Graph ; l'injection OData est impossible par construction.
    """
    clauses = [f"receivedDateTime ge {_utc(query.since or _EPOCH)}"]
    if query.until:
        clauses.append(f"receivedDateTime lt {_utc(query.until)}")
    if query.unread is not None:
        clauses.append(f"isRead eq {'false' if query.unread else 'true'}")
    return " and ".join(clauses)


def first_page_url(query: MailQuery) -> str:
    # Avec un filtre de texte, la limite s'applique APRÈS le tri par notre code.
    page = PAGE_SIZE if has_text_filter(query) else min(query.limit or PAGE_SIZE, PAGE_SIZE)
    params = urllib.parse.urlencode(
        {
            "$filter": build_filter(query),
            "$orderby": "receivedDateTime desc",
            "$select": SELECT,
            "$top": str(page),
        }
    )
    return f"{GRAPH}/me/mailFolders/inbox/messages?{params}"


class GraphMailSource:
    """Lit la boîte de réception (pas les indésirables), filtrée chez Graph (ADR 0012)."""

    def __init__(
        self,
        token_provider: TokenProvider,
        fetch: Fetch = http_get_json,
        max_fetch: int = MAX_FETCH,
    ) -> None:
        self._token = token_provider
        self._fetch = fetch
        self._max_fetch = max_fetch

    def find(self, query: MailQuery) -> list[Email]:
        token = self._token()
        url: str | None = first_page_url(query)
        wanted = min(query.limit or self._max_fetch, self._max_fetch)
        found: list[Email] = []
        scanned = 0  # garde-fou : mails téléchargés, qu'ils correspondent ou non
        while url and len(found) < wanted and scanned < self._max_fetch:
            # Le jeton ne part JAMAIS ailleurs que chez Graph, même si une réponse
            # (falsifiée ou modifiée) proposait une autre adresse de page suivante.
            if not url.startswith(GRAPH + "/"):
                raise MailSourceError("lien de page suivante hors de Graph : refusé")
            data = self._fetch(url, token)
            for raw in data.get("value", []):
                scanned += 1
                mail = self._to_email(raw)
                if matches(query, mail):  # le texte, sans accents ni casse (même code que
                    found.append(mail)  # la fausse source)
            next_link = data.get("@odata.nextLink")
            url = next_link if isinstance(next_link, str) else None
        return found[:wanted]

    # --- Contexte des brouillons et de l'agent mail (ADR 0020, 0021) ------------------------
    def thread(self, mail: Email) -> list[Email]:
        """Le fil du mail : tous les dossiers (y compris les mails envoyés). L'identifiant de
        conversation vient de Graph, jamais d'un LLM ; il est tout de même échappé."""
        if not mail.conversation_id:
            return [mail]
        conversation = mail.conversation_id.replace("'", "''")
        params = urllib.parse.urlencode(
            {
                "$filter": f"conversationId eq '{conversation}'",
                "$select": SELECT,
                "$top": str(THREAD_MAX),
            }
        )
        data = self._fetch(f"{GRAPH}/me/messages?{params}", self._token())
        return [self._to_email(raw) for raw in data.get("value", [])]

    def sent_contacts(self) -> list[Contact]:
        """Les personnes à qui Hamza a écrit (D30) : destinataires de ses mails envoyés."""
        params = urllib.parse.urlencode(
            {
                "$select": "toRecipients,sentDateTime",
                "$orderby": "sentDateTime desc",
                "$top": str(SENT_MAX),
            }
        )
        data = self._fetch(f"{GRAPH}/me/mailFolders/sentitems/messages?{params}", self._token())
        contacts: list[Contact] = []
        for raw in data.get("value", []):
            try:
                sent = _SentMessage.model_validate(raw)
            except ValidationError as exc:
                raise MailSourceError("mail envoyé au format inattendu") from exc
            for recipient in sent.toRecipients:
                address = recipient.emailAddress
                if address.address:
                    contacts.append(
                        Contact(
                            name=address.name or address.address,
                            address=address.address,
                            last_sent=sent.sentDateTime,
                        )
                    )
        return contacts

    @staticmethod
    def _to_email(raw: Any) -> Email:
        try:
            return email_from_graph(GraphMessage.model_validate(raw))
        except ValidationError as exc:
            # Échec bruyant plutôt qu'un mail ignoré en silence. Les noms de champs sont
            # journalisés, jamais leur valeur (règle 7).
            fields = [error["loc"] for error in exc.errors()]
            logger.warning("message Graph au format inattendu, champs : %s", fields)
            raise MailSourceError("message Graph au format inattendu") from exc


class _SentMessage(BaseModel):
    toRecipients: list[GraphRecipient] = Field(default_factory=list)
    sentDateTime: datetime
