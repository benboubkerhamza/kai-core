"""La décision produite par le cerveau de Kai, et le schéma JSON qui la contraint (ADR 0004)."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Action(StrEnum):
    CALL_CAPABILITY = "call_capability"
    ANSWER = "answer"


class Decision(BaseModel):
    """Validation de la FORME et de la cohérence. Le sens (capacité connue, paramètres valides)
    est vérifié ensuite par Kai avec le registre et le modèle d'entrée de la capacité."""

    model_config = ConfigDict(extra="forbid")

    action: Action
    capability: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    answer: str | None = None
    # ADR 0014 : question fermée ou de comptage → après la capacité, une phrase courte
    # formulée à partir des FAITS (jamais de `display`).
    then_answer: bool = False

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.action is Action.CALL_CAPABILITY and not self.capability:
            raise ValueError("call_capability sans capacité")
        if self.action is Action.ANSWER and not (self.answer and self.answer.strip()):
            raise ValueError("answer sans réponse")
        return self


def decision_schema(capability_names: Sequence[str]) -> dict[str, Any]:
    """Schéma JSON passé au LLM. La liste des capacités est FERMÉE (enum) et générée
    depuis le registre : le LLM ne peut pas inventer une capacité."""
    if not capability_names:
        return {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": [Action.ANSWER.value]},
                "answer": {"type": "string"},
            },
            "required": ["action", "answer"],
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": [a.value for a in Action]},
            "capability": {"type": "string", "enum": list(capability_names)},
            "params": {"type": "object"},
            "answer": {"type": "string"},
            "then_answer": {"type": "boolean"},
        },
        "required": ["action"],
        "additionalProperties": False,
    }
