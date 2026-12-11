"""La décision produite par le cerveau de Kai, et le schéma JSON qui la contraint (ADR 0004)."""

from collections.abc import Sequence
from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Action(StrEnum):
    CALL_CAPABILITY = "call_capability"
    ANSWER = "answer"
    HANDOFF = "handoff"  # passer la main à un agent de domaine (ADR 0021)


class Decision(BaseModel):
    """Validation de la FORME et de la cohérence. Le sens (capacité connue, paramètres valides)
    est vérifié ensuite par Kai avec le registre et le modèle d'entrée de la capacité."""

    model_config = ConfigDict(extra="forbid")

    action: Action
    capability: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    answer: str | None = None
    agent: str | None = None  # pour HANDOFF
    # ADR 0014 : question fermée ou de comptage → après la capacité, une phrase courte
    # formulée à partir des FAITS (jamais de `display`).
    then_answer: bool = False

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.action is Action.CALL_CAPABILITY and not self.capability:
            raise ValueError("call_capability sans capacité")
        if self.action is Action.ANSWER and not (self.answer and self.answer.strip()):
            raise ValueError("answer sans réponse")
        if self.action is Action.HANDOFF and not self.agent:
            raise ValueError("handoff sans agent")
        return self


def decision_schema(
    capability_names: Sequence[str], agent_names: Sequence[str] = ()
) -> dict[str, Any]:
    """Schéma JSON passé au LLM. Les listes des capacités et des agents sont FERMÉES (enum)
    et générées depuis le registre : le LLM ne peut rien inventer."""
    if agent_names:
        actions = [a.value for a in Action]
        properties: dict[str, Any] = {
            "action": {"type": "string", "enum": actions},
            "agent": {"type": "string", "enum": list(agent_names)},
            "answer": {"type": "string"},
            "then_answer": {"type": "boolean"},
        }
        if capability_names:
            properties["capability"] = {"type": "string", "enum": list(capability_names)}
            properties["params"] = {"type": "object"}
        else:
            properties["action"]["enum"] = [Action.ANSWER.value, Action.HANDOFF.value]
        return {
            "type": "object",
            "properties": properties,
            "required": ["action"],
            "additionalProperties": False,
        }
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
            "action": {
                "type": "string",
                "enum": [Action.CALL_CAPABILITY.value, Action.ANSWER.value],
            },
            "capability": {"type": "string", "enum": list(capability_names)},
            "params": {"type": "object"},
            "answer": {"type": "string"},
            "then_answer": {"type": "boolean"},
        },
        "required": ["action"],
        "additionalProperties": False,
    }
