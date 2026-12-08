"""Interface du moteur LLM (ADR 0002) : aucun code n'appelle un moteur précis en dehors de son
implémentation. Changer de moteur = écrire une nouvelle classe qui respecte ce protocole."""

from typing import Any, Protocol


class LLMError(Exception):
    """Le moteur LLM n'a pas pu produire de réponse exploitable."""


class LLMClient(Protocol):
    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Renvoie un objet JSON conforme à `schema`. Le LLM ne dispose d'AUCUN outil.

        Lève `LLMError` en cas d'échec.
        """
        ...
