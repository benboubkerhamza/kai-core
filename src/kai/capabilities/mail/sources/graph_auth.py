"""Connexion à Microsoft Graph (ADR 0003) et rangement du jeton (ADR 0009).

- Device code flow, client public : aucun secret applicatif.
- Le cache de jetons MSAL (seul secret) est chiffré par DPAPI, hors du dépôt. Pas de repli
  en clair : si le chiffrement est indisponible, on échoue.
- La connexion interactive est une commande à part (`uv run kai-login`) ; la capacité Mail
  ne fait que des acquisitions silencieuses.
"""

import os
import sys
from pathlib import Path
from typing import Any

import msal
from dotenv import load_dotenv
from msal_extensions import PersistedTokenCache, build_encrypted_persistence

from kai.capabilities.mail.models import MailAuthError, MailSourceError

AUTHORITY = "https://login.microsoftonline.com/consumers"  # comptes Microsoft perso
SCOPES = ["Mail.Read"]  # moindre privilège ; MSAL ajoute openid, profile, offline_access


def default_cache_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "kai" / "msal_cache.bin"


def build_app(client_id: str, cache_path: Path | None = None) -> Any:
    """Application MSAL avec cache chiffré. `Any` : msal n'est pas typé."""
    path = cache_path or default_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    persistence = build_encrypted_persistence(str(path))  # DPAPI sous Windows
    cache = PersistedTokenCache(persistence)
    return msal.PublicClientApplication(client_id, authority=AUTHORITY, token_cache=cache)


class MsalTokenProvider:
    """Fournit un jeton d'accès SANS interaction, à partir du cache."""

    def __init__(self, app: Any) -> None:
        self._app = app

    def is_logged_in(self) -> bool:
        return bool(self._app.get_accounts())

    def __call__(self) -> str:
        try:
            accounts = self._app.get_accounts()
            if not accounts:
                raise MailAuthError("aucun compte connecté")
            result = self._app.acquire_token_silent(SCOPES, account=accounts[0])
        except OSError as exc:  # réseau (les erreurs de `requests` dérivent d'OSError)
            raise MailSourceError("serveur d'authentification injoignable") from exc
        if not result or "access_token" not in result:
            raise MailAuthError("jeton expiré ou révoqué")
        return str(result["access_token"])


def login() -> None:
    """`uv run kai-login` : connexion interactive (device code flow), une fois."""
    load_dotenv()
    client_id = os.environ.get("KAI_GRAPH_CLIENT_ID")
    if not client_id:
        sys.exit("KAI_GRAPH_CLIENT_ID manquant (voir .env.example).")
    app = build_app(client_id)
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        sys.exit(f"Échec de la connexion : {flow.get('error')}")
    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        sys.exit(f"Échec de la connexion : {result.get('error')}")
    print(f"\nConnecté. Droits accordés : {result.get('scope', '?')}")
    print(f"Jeton chiffré dans : {default_cache_path()}")
