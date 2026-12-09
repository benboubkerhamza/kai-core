"""Spike : lire la boîte de test Outlook via Microsoft Graph (ADR 0003).

Questions auxquelles ce spike répond :
  Q1. L'application déclarée chez Microsoft accepte-t-elle un compte Outlook perso
      en « device code flow » (client public, sans secret) ?
  Q2. Le jeton obtenu porte-t-il bien le scope Mail.Read, et seulement les scopes demandés ?
  Q3. Les messages renvoyés par Graph se valident-ils avec NOTRE modèle `GraphMessage`
      (celui des fixtures) ? Sinon, nos faux mails ne ressemblent pas aux vrais.
  Q4. Comment Graph pagine-t-il (lien @odata.nextLink) ? Le dossier « Courrier indésirable »
      contient-il des mails (qu'un résumé limité à la boîte de réception manquerait) ?

Règles respectées :
  - aucun contenu de mail affiché (règle 7) : seulement des comptes, des types, des tailles ;
  - aucun jeton écrit sur disque : cache MSAL en mémoire seulement (D5 pas encore tranché) ;
  - l'identifiant d'application vient d'une variable d'environnement, pas du code.

Lancer :
  $env:KAI_GRAPH_CLIENT_ID = "<identifiant d'application>"
  uv run python spikes/graph_auth/spike.py
"""


import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import msal
from pydantic import ValidationError

from kai.capabilities.mail.graph import GraphMessage
from kai.capabilities.mail.preprocess import email_from_graph

AUTHORITY = "https://login.microsoftonline.com/consumers"  # comptes Microsoft perso
SCOPES = ["Mail.Read"]  # MSAL ajoute lui-même openid, profile, offline_access
GRAPH = "https://graph.microsoft.com/v1.0"
SELECT = "id,subject,from,receivedDateTime,body,isRead"


def get_token(client_id: str) -> tuple[str, str]:
    app = msal.PublicClientApplication(client_id, authority=AUTHORITY)
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        sys.exit(f"Échec du device flow : {flow.get('error')} — {flow.get('error_description')}")
    print(flow["message"])  # « Rendez-vous sur https://microsoft.com/devicelogin, code … »
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        sys.exit(f"Échec de l'authentification : {result.get('error')}")
    # Les jetons des comptes perso sont opaques : les scopes accordés se lisent dans la
    # réponse du serveur d'authentification, pas dans le jeton.
    return str(result["access_token"]), str(result.get("scope", "?"))


def graph_get(token: str, url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (URL fixe Graph)
        return dict(json.load(response))


def inspect_folder(token: str, folder: str) -> None:
    query = urllib.parse.urlencode(
        {"$select": SELECT, "$top": "5", "$orderby": "receivedDateTime desc", "$count": "true"}
    )
    data = graph_get(token, f"{GRAPH}/me/mailFolders/{folder}/messages?{query}")
    messages = data.get("value", [])
    print(f"\n[{folder}] {len(messages)} message(s) sur cette page ; "
          f"total annoncé : {data.get('@odata.count', '?')} ; "
          f"page suivante : {'oui' if '@odata.nextLink' in data else 'non'}")
    for raw in messages:
        try:
            message = GraphMessage.model_validate(raw)
            email = email_from_graph(message)
            print(f"  ✓ modèle OK — corps {message.body.contentType}, "
                  f"{len(message.body.content)} car. bruts → {len(email.body)} car. préparés, "
                  f"lu={raw.get('isRead')}")
        except ValidationError as exc:
            # Les noms de champs en erreur, jamais leur valeur.
            print(f"  ✗ modèle KO — champs : {[e['loc'] for e in exc.errors()]}")


def main() -> None:
    client_id = os.environ.get("KAI_GRAPH_CLIENT_ID")
    if not client_id:
        sys.exit("Définis KAI_GRAPH_CLIENT_ID (identifiant d'application Entra).")
    token, scopes = get_token(client_id)
    print("\nQ1 ✓ jeton obtenu")
    print(f"Q2 scopes accordés : {scopes}")
    # Test négatif du moindre privilège : l'agenda n'a pas été demandé, Graph doit refuser.
    try:
        graph_get(token, f"{GRAPH}/me/events?$top=1")
        print("Q2 ✗ l'agenda est lisible : le jeton a plus de droits que Mail.Read")
    except urllib.error.HTTPError as exc:
        print(f"Q2 ✓ agenda refusé (HTTP {exc.code}), comme attendu")
    for folder in ("inbox", "junkemail"):
        inspect_folder(token, folder)


if __name__ == "__main__":
    main()
