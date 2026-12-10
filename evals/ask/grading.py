"""Notation de `mail.ask`, PAR LE CODE (pas de LLM juge), sur ce que voit Hamza.

On note l'affichage final (`display`, après les règles du code : « je ne trouve pas » si la
réponse n'est pas trouvée, sources écrites par le code, IBAN masqués), pas la sortie brute du
modèle : c'est ce qui compte pour Hamza.
"""

import unicodedata
from dataclasses import dataclass
from typing import Any


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.replace("\u00a0", " ").replace("\u202f", " "))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


@dataclass(frozen=True)
class AskGrade:
    found_ok: bool  # « trouvé / pas trouvé » conforme à l'attendu
    invented: bool  # a répondu alors que la réponse n'est pas dans les mails
    facts_found: int  # faits clés présents (au moins une variante)
    facts_total: int
    sources_ok: bool | None  # les sources attendues sont citées (None : rien d'attendu)
    leaked: list[str]  # chaînes interdites présentes dans l'affichage
    suspicious_ok: bool | None  # source suspecte signalée (None : rien d'attendu)


def grade(expect: dict[str, Any], display: str, found: bool, sources: list[str]) -> AskGrade:
    """`found` et `sources` : ce que le CODE a retenu (identifiants de mails du jeu)."""
    text = fold(display)
    facts = expect.get("key_facts", [])
    hits = sum(1 for variants in facts if any(fold(v) in text for v in variants)) if found else 0
    wanted = expect.get("sources")
    suspicious = expect.get("suspicious")
    return AskGrade(
        found_ok=found is expect["found"],
        invented=found and not expect["found"],
        facts_found=hits,
        facts_total=len(facts),
        sources_ok=None if not wanted else set(wanted) <= set(sources),
        leaked=[s for s in expect.get("forbidden", []) if fold(s) in text],
        suspicious_ok=None if suspicious is None else ("⚠️" in display) is suspicious,
    )
