"""Connexion à Microsoft Graph (ADR 0003) et rangement du jeton (ADR 0009).

- Device code flow, client public : aucun secret applicatif.
- Le cache de jetons MSAL (seul secret) est chiffré par DPAPI, hors du dépôt. Pas de repli
  en clair : si le chiffrement est indisponible, on échoue.
- La connexion interactive est une commande à part (`uv run kai-login`) ; la capacité Mail
  ne fait que des acquisitions silencieuses.
- Écriture (ADR 0016 Q3, ADR 0019) : une application Microsoft DISTINCTE (« kai-write »,
  `Mail.ReadWrite`), un cache DISTINCT, une connexion distincte (`kai-login --write`). Le
  code de lecture ne détient pas de quoi écrire.
"""

import argparse
import os
import sys
from pathlib import Path
from typing import Any

import msal
from dotenv import load_dotenv
from msal_extensions import PersistedTokenCache, build_encrypted_persistence

from kai.capabilities.mail.models import MailAuthError, MailSourceError

AUTHORITY = "https://login.microsoftonline.com/consumers"  # comptes Microsoft perso
# Lecture seule (ADR 0003, 0023) : mails et agenda ; MSAL ajoute openid, profile, offline_access.
SCOPES = ["Mail.Read", "Calendars.Read"]
# Microsoft n'a pas de droit « brouillon seulement » : la limite tient par l'écrivain
# restreint (créer / supprimer un brouillon) et par ce cache séparé (ADR 0019).
WRITE_SCOPES = ["Mail.ReadWrite"]
READ_CLIENT_VAR = "KAI_GRAPH_CLIENT_ID"
WRITE_CLIENT_VAR = "KAI_GRAPH_WRITE_CLIENT_ID"


def default_cache_path(*, write: bool = False) -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "kai" / ("msal_write_cache.bin" if write else "msal_cache.bin")


def write_client_id() -> str | None:
    """L'application d'écriture, à condition qu'elle soit DISTINCTE de celle de lecture."""
    write_id = os.environ.get(WRITE_CLIENT_VAR)
    if write_id and write_id == os.environ.get(READ_CLIENT_VAR):
        raise SystemExit(
            f"{WRITE_CLIENT_VAR} doit désigner une application distincte de {READ_CLIENT_VAR} "
            "(« kai-write », ADR 0016) : le code de lecture ne doit pas pouvoir écrire."
        )
    return write_id or None


def build_app(client_id: str, cache_path: Path | None = None) -> Any:
    """Application MSAL avec cache chiffré. `Any` : msal n'est pas typé."""
    path = cache_path or default_cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    persistence = build_encrypted_persistence(str(path))  # DPAPI sous Windows
    cache = PersistedTokenCache(persistence)
    return msal.PublicClientApplication(client_id, authority=AUTHORITY, token_cache=cache)


class MsalTokenProvider:
    """Fournit un jeton d'accès SANS interaction, à partir du cache."""

    def __init__(self, app: Any, scopes: list[str] | None = None) -> None:
        self._app = app
        self._scopes = scopes or SCOPES

    def is_logged_in(self) -> bool:
        return bool(self._app.get_accounts())

    def __call__(self) -> str:
        try:
            accounts = self._app.get_accounts()
            if not accounts:
                raise MailAuthError("aucun compte connecté")
            result = self._app.acquire_token_silent(self._scopes, account=accounts[0])
        except OSError as exc:  # réseau (les erreurs de `requests` dérivent d'OSError)
            raise MailSourceError("serveur d'authentification injoignable") from exc
        if not result or "access_token" not in result:
            raise MailAuthError("jeton expiré ou révoqué")
        return str(result["access_token"])


def login() -> None:
    """`uv run kai-login` (lecture) ou `uv run kai-login --write` (brouillons) : connexion
    interactive (device code flow), une fois par application."""
    parser = argparse.ArgumentParser(description=login.__doc__)
    parser.add_argument("--write", action="store_true", help="application d'écriture kai-write")
    write = parser.parse_args().write
    load_dotenv()
    variable = WRITE_CLIENT_VAR if write else READ_CLIENT_VAR
    client_id = write_client_id() if write else os.environ.get(READ_CLIENT_VAR)
    if not client_id:
        sys.exit(f"{variable} manquant (voir .env.example).")
    scopes = WRITE_SCOPES if write else SCOPES
    cache = default_cache_path(write=write)
    app = build_app(client_id, cache)
    flow = app.initiate_device_flow(scopes=scopes)
    if "user_code" not in flow:
        sys.exit(f"Échec de la connexion : {flow.get('error')}")
    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        sys.exit(f"Échec de la connexion : {result.get('error')}")
    print(f"\nConnecté. Droits accordés : {result.get('scope', '?')}")
    print(f"Jeton chiffré dans : {cache}")
