"""Écrivain Graph : créer un brouillon, supprimer CE brouillon. Rien d'autre (ADR 0016 Q4,
ADR 0019, 0020).

Le jeton vient de l'application DISTINCTE « kai-write » (cache distinct). Microsoft n'offre
pas de droit « brouillon seulement » (`Mail.ReadWrite` permet aussi de déplacer et de
supprimer) : la limite tient ici, par le code.

Deux pièges verrouillés :
- **Reply-To** : `createReply` adresse la réponse à l'en-tête « Reply-To » du mail d'origine
  s'il existe. Un mail piégé peut y mettre l'adresse de l'attaquant : le brouillon partirait
  ailleurs que ce qu'Hamza a vu. Le code vérifie les destinataires du brouillon créé et les
  remplace par l'adresse affichée dans l'aperçu.
- **Supprimer** : seulement un brouillon (`isDraft`), jamais un mail reçu.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

from kai.capabilities.mail.models import DraftContent, MailAuthError, MailSourceError
from kai.capabilities.mail.sources.graph import GRAPH

logger = logging.getLogger(__name__)

# (méthode, url, jeton, corps JSON ou None) -> réponse JSON (vide pour DELETE)
Request = Callable[[str, str, str, dict[str, Any] | None], dict[str, Any]]
TokenProvider = Callable[[], str]


def http_json(method: str, url: str, token: str, body: dict[str, Any] | None) -> dict[str, Any]:
    if not url.startswith(GRAPH + "/"):
        raise MailSourceError("URL hors de Graph : refusée")  # le jeton ne part que chez Graph
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(  # noqa: S310 (URL vérifiée : toujours sous GRAPH)
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            raw = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            raise MailAuthError("Graph a refusé le jeton d'écriture") from exc
        raise MailSourceError(f"Graph a répondu HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MailSourceError("Graph injoignable") from exc
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except ValueError as exc:
        raise MailSourceError("réponse Graph illisible") from exc
    if not isinstance(parsed, dict):
        raise MailSourceError("réponse Graph inattendue")
    return parsed


def _message_url(message_id: str, suffix: str = "") -> str:
    # Les identifiants viennent de Graph, jamais d'un LLM ; encodés quand même.
    return f"{GRAPH}/me/messages/{urllib.parse.quote(message_id, safe='')}{suffix}"


def _recipient(content: DraftContent) -> dict[str, Any]:
    return {"emailAddress": {"address": content.to_address, "name": content.to_name}}


class GraphDraftWriter:
    def __init__(self, token_provider: TokenProvider, request: Request = http_json) -> None:
        self._token = token_provider
        self._request = request

    def create_draft(self, content: DraftContent) -> str:
        token = self._token()
        if content.reply_to_id:
            # Réponse : Graph cite le mail d'origine ; notre corps est le « commentaire ».
            draft = self._request(
                "POST",
                _message_url(content.reply_to_id, "/createReply"),
                token,
                {"comment": content.body},
            )
            draft_id = _draft_id(draft)
            addresses = [
                str(r.get("emailAddress", {}).get("address", "")).casefold()
                for r in draft.get("toRecipients", [])
                if isinstance(r, dict)
            ]
            if addresses != [content.to_address.casefold()]:
                # Reply-To d'origine différent de l'expéditeur affiché : on impose l'adresse
                # qu'Hamza a vue dans l'aperçu (jamais de destinataire caché).
                logger.warning("destinataires de createReply corrigés (%d trouvés)", len(addresses))
                self._request(
                    "PATCH", _message_url(draft_id), token, {"toRecipients": [_recipient(content)]}
                )
            return draft_id
        draft = self._request(
            "POST",
            f"{GRAPH}/me/messages",
            token,
            {
                "subject": content.subject,
                "body": {"contentType": "Text", "content": content.body},
                "toRecipients": [_recipient(content)],
            },
        )
        return _draft_id(draft)

    def delete_draft(self, draft_id: str) -> None:
        token = self._token()
        message = self._request("GET", _message_url(draft_id, "?$select=isDraft"), token, None)
        if message.get("isDraft") is not True:
            raise MailSourceError("refus : ce n'est pas un brouillon")
        self._request("DELETE", _message_url(draft_id), token, None)


def _draft_id(draft: dict[str, Any]) -> str:
    draft_id = draft.get("id")
    if not isinstance(draft_id, str) or not draft_id:
        raise MailSourceError("brouillon créé sans identifiant")
    return draft_id
