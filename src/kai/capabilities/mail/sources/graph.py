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

from pydantic import ValidationError

from kai.capabilities.mail.graph import GraphMessage
from kai.capabilities.mail.models import Email, MailAuthError, MailSourceError
from kai.capabilities.mail.preprocess import email_from_graph

logger = logging.getLogger(__name__)

GRAPH = "https://graph.microsoft.com/v1.0"
SELECT = "id,subject,from,receivedDateTime,body"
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


def first_page_url(since: datetime) -> str:
    since_utc = since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    query = urllib.parse.urlencode(
        {
            "$filter": f"receivedDateTime ge {since_utc}",
            "$orderby": "receivedDateTime desc",
            "$select": SELECT,
            "$top": str(PAGE_SIZE),
        }
    )
    return f"{GRAPH}/me/mailFolders/inbox/messages?{query}"


class GraphMailSource:
    """Lit la boîte de réception (pas les indésirables) depuis une date."""

    def __init__(
        self,
        token_provider: TokenProvider,
        fetch: Fetch = http_get_json,
        max_fetch: int = MAX_FETCH,
    ) -> None:
        self._token = token_provider
        self._fetch = fetch
        self._max_fetch = max_fetch

    def list_since(self, since: datetime) -> list[Email]:
        token = self._token()
        url: str | None = first_page_url(since)
        mails: list[Email] = []
        while url and len(mails) < self._max_fetch:
            # Le jeton ne part JAMAIS ailleurs que chez Graph, même si une réponse
            # (falsifiée ou modifiée) proposait une autre adresse de page suivante.
            if not url.startswith(GRAPH + "/"):
                raise MailSourceError("lien de page suivante hors de Graph : refusé")
            data = self._fetch(url, token)
            for raw in data.get("value", []):
                mails.append(self._to_email(raw))
            next_link = data.get("@odata.nextLink")
            url = next_link if isinstance(next_link, str) else None
        return mails[: self._max_fetch]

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
