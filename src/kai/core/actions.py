"""État des actions dans une session (ADR 0015) : proposition en attente, journal d'annulation,
lecture par le CODE des réponses d'Hamza (« oui », « oui 47 », « annule »).

Le LLM n'interprète jamais une confirmation : il pourrait décider à la place d'Hamza qu'il
a dit oui (option ii, écartée). Ces mots exacts sont lus ici, avant le cerveau.
"""

import re
from dataclasses import dataclass
from typing import Any

from kai.core.contract import ActionCapability, Proposal
from kai.core.policy import Verdict

CONFIRM_WORD = "oui"
UNDO_PHRASES = frozenset(
    {"annule", "annuler", "annule ça", "annule ca", "annule la dernière action"}
)
CANCEL_PHRASES = frozenset({"non", "annule", "annuler", "laisse tomber", "stop"})


def normalize(message: str) -> str:
    """Minuscules, espaces réduits, ponctuation finale retirée : « Oui. » == « oui »."""
    text = re.sub(r"\s+", " ", message.strip().lower())
    return text.rstrip(" .!")


@dataclass(frozen=True)
class PendingAction:
    """Une seule proposition en attente ; elle expire au message suivant d'Hamza."""

    capability: ActionCapability[Any]
    proposal: Proposal
    verdict: Verdict
    code: str | None = None  # pour CONFIRM_WITH_CODE
    owner: str | None = None  # agent qui l'a proposée ; None = le cerveau

    def expected(self) -> str:
        return f"{CONFIRM_WORD} {self.code}" if self.code else CONFIRM_WORD

    def is_confirmed_by(self, message: str) -> bool:
        return normalize(message) == self.expected()


def is_confirm_attempt(message: str) -> bool:
    """« oui » ou « oui 12 » : Hamza a voulu confirmer, mais pas avec les mots attendus."""
    return re.fullmatch(rf"{CONFIRM_WORD}( \d+)?", normalize(message)) is not None


def is_cancel(message: str) -> bool:
    return normalize(message) in CANCEL_PHRASES


def is_undo(message: str) -> bool:
    return normalize(message) in UNDO_PHRASES


@dataclass(frozen=True)
class JournalEntry:
    capability: ActionCapability[Any]
    record: Any
    owner: str | None = None


class UndoJournal:
    """Actions exécutées et réversibles de la session, en mémoire (perdu à la fermeture)."""

    def __init__(self) -> None:
        self._entries: list[JournalEntry] = []

    def push(self, entry: JournalEntry) -> None:
        self._entries.append(entry)

    def pop(self) -> JournalEntry | None:
        return self._entries.pop() if self._entries else None

    def __len__(self) -> int:
        return len(self._entries)
