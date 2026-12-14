"""Fenêtre de Kai (ADR 0025) : une fenêtre native (pywebview, WebView2) qui affiche une page
HTML locale, et qui parle à Kai par un pont direct, SANS serveur réseau.

    uv run kai-app

Le cœur ne change pas : comme le terminal, la fenêtre n'est qu'une interface autour de
`Kai.handle(message) → Reply`. Elle reçoit en plus les vues typées que la page dessine.
"""

import logging
import os
import threading
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from dotenv import load_dotenv

from kai.core.kai import Kai, Reply
from kai.interfaces.cli import _setup_logging, build_kai
from kai.llm.claude_cli import cli_version, version_warning

logger = logging.getLogger(__name__)

PAGE = Path(__file__).parent / "web" / "index.html"
MAX_MESSAGE_CHARS = 4000  # un message tapé, pas un document collé
BUSY = "Kai répond déjà à un message : attends sa réponse."
FAILED = "Kai a rencontré une erreur. Les détails sont dans les logs."


class Refillable(Protocol):
    def refill(self) -> None: ...
    def close(self) -> None: ...


class Bridge:
    """Ce que la page peut appeler, et RIEN d'autre.

    pywebview expose à la page toutes les méthodes publiques de cet objet, ET celles des
    objets rangés dans ses attributs publics : Kai, les clients LLM, le verrou restent donc
    PRIVÉS (préfixe « _ »). La page ne peut qu'envoyer un message (`send`) et demander l'état
    de départ (`hello`) : moindre privilège appliqué au pont.

    pywebview exécute chaque appel de la page dans un fil à part : la fenêtre ne fige pas
    pendant que Kai réfléchit. Kai n'étant pas fait pour deux messages à la fois, un verrou
    les sérialise ; un second message pendant une réponse est refusé, pas mis en file.
    """

    def __init__(
        self,
        kai: Kai,
        warm_clients: Sequence[Refillable],
        source: str,
        warning: str | None = None,
    ) -> None:
        self._kai = kai
        self._warm_clients = warm_clients
        self._source = source
        self._warning = warning  # calculé avant d'ouvrir la fenêtre (`claude --version` est lent)
        self._lock = threading.Lock()

    def hello(self) -> dict[str, Any]:
        """État de départ affiché par la page."""
        return {
            "source": self._source,
            "mode": self._kai.mode,
            "warning": self._warning,
        }

    def send(self, message: object) -> dict[str, Any]:
        """Un message d'Hamza → la réponse de Kai et ses vues, en JSON."""
        if not isinstance(message, str) or not message.strip():
            return {"error": "Message vide."}
        if len(message) > MAX_MESSAGE_CHARS:
            return {"error": f"Message trop long (plus de {MAX_MESSAGE_CHARS} caractères)."}
        if not self._lock.acquire(blocking=False):
            return {"error": BUSY}
        try:
            reply = self._kai.handle(message.strip())
        except Exception as exc:
            # Le type seulement : un message d'erreur peut contenir du contenu externe
            # (règle 7 : aucun contenu de mail dans les logs).
            logger.error("message en échec : %s", type(exc).__name__)
            return {"error": FAILED, "mode": self._kai.mode}
        finally:
            self._lock.release()
        # D34 : les processus de réserve démarrent APRÈS la réponse, pendant qu'Hamza lit.
        threading.Thread(target=self._refill, daemon=True).start()
        return _to_page(reply, self._kai.mode)

    def _refill(self) -> None:
        with self._lock:  # jamais pendant un message
            for client in self._warm_clients:
                client.refill()


def _to_page(reply: Reply, mode: str | None) -> dict[str, Any]:
    """La réponse telle que la page la reçoit. Les vues peuvent contenir du texte non fiable
    (corps de mail, titre d'événement) : la page les affiche en TEXTE, jamais en HTML."""
    return {
        "text": reply.text,
        "agent": reply.agent,
        "mode": mode,  # qui écoute le prochain message
        "views": [view.model_dump(mode="json") for view in reply.views],
    }


def main() -> None:
    import webview  # import local : les tests du pont ne dépendent pas de la fenêtre

    load_dotenv()  # configuration NON secrète uniquement (ADR 0009)
    _setup_logging()
    kai, warm_clients = build_kai()
    source = os.environ.get("KAI_MAIL_SOURCE", "fake")
    bridge = Bridge(kai, warm_clients, source, version_warning(cli_version()))
    # Chargée depuis un FICHIER du paquet : aucun serveur, aucun port ouvert (spike D37).
    webview.create_window(
        "Kai",
        url=str(PAGE),
        js_api=bridge,
        width=1200,
        height=760,
        min_size=(800, 500),
        background_color="#0b1020",
    )
    try:
        webview.start(private_mode=True)  # aucun cookie ni stockage gardé entre deux sessions
    finally:
        for client in warm_clients:
            client.close()


if __name__ == "__main__":
    main()
