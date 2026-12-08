"""Doublures de test : aucun appel LLM réel dans les tests."""

from dataclasses import dataclass, field
from typing import Any

from kai.llm.base import LLMError


@dataclass
class LLMCall:
    system: str
    prompt: str
    schema: dict[str, Any]


@dataclass
class FakeLLM:
    """Renvoie les réponses programmées, dans l'ordre, et enregistre chaque appel.

    Une réponse de type `LLMError` est levée au lieu d'être renvoyée.
    """

    responses: list[dict[str, Any] | LLMError] = field(default_factory=list)
    calls: list[LLMCall] = field(default_factory=list)

    def complete_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(LLMCall(system, prompt, schema))
        if not self.responses:
            raise AssertionError("FakeLLM appelé plus de fois que prévu")
        response = self.responses.pop(0)
        if isinstance(response, LLMError):
            raise response
        return response
