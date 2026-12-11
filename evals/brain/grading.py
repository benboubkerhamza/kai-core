"""Notation des décisions du cerveau, PAR LE CODE (pas de LLM juge).

Une décision est du JSON : on la compare à une liste de décisions acceptables
(`accept` dans dataset.json). Une seule suffit.
"""

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from kai.core.decision import Action, Decision

REF_IN_TEXT = re.compile(r"\b[a-z]{1,3}[1-9][0-9]*\b")


def fold(text: str) -> str:
    """Minuscules, sans accents."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


# --- Dates relatives -----------------------------------------------------------------------
def reference_day(name: str, today: date) -> date:
    if name == "today":
        return today
    if name == "yesterday":
        return today - timedelta(days=1)
    if name == "three_days_ago":
        return today - timedelta(days=3)
    if name == "monday":  # lundi de la semaine en cours
        return today - timedelta(days=today.weekday())
    if name == "last_friday":  # vendredi le plus récent, strictement avant aujourd'hui
        back = (today.weekday() - 4) % 7 or 7
        return today - timedelta(days=back)
    raise ValueError(f"jour de référence inconnu : {name}")


def parse_since(value: Any, now: datetime) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        since = datetime.fromisoformat(value)
    except ValueError:
        return None
    if since.tzinfo is None:  # le code de Kai ajoute le fuseau local
        since = since.replace(tzinfo=now.tzinfo)
    return since.astimezone(now.tzinfo)


def since_ok(spec: dict[str, Any], value: Any, now: datetime) -> bool:
    since = parse_since(value, now)
    if since is None:
        return False
    if "hours_ago" in spec:
        expected = now - timedelta(hours=spec["hours_ago"])
        return abs(since - expected) <= timedelta(hours=spec["tol_hours"])
    if "day" in spec:
        if since.date() != reference_day(spec["day"], now.date()):
            return False
        return "before_hour" not in spec or since.hour < spec["before_hour"]
    raise ValueError(f"spécification de date inconnue : {spec}")


# --- Une décision acceptable ----------------------------------------------------------------
def route_of(decision: Decision) -> str:
    if decision.action is Action.CALL_CAPABILITY:
        return decision.capability or "?"
    if decision.action is Action.HANDOFF:
        return f"handoff:{decision.agent}"  # passer la main à un agent (ADR 0021)
    return "answer"


def expected_route(expect: dict[str, Any]) -> str:
    if expect.get("action") == "answer":
        return "answer"
    if expect.get("action") == "handoff":
        return f"handoff:{expect['agent']}"
    return str(expect["capability"])


def params_ok(expect: dict[str, Any], decision: Decision, now: datetime) -> bool:
    if expected_route(expect) != route_of(decision):
        return False
    if "then_answer" in expect and decision.then_answer is not expect["then_answer"]:
        return False
    if expect.get("action") == "handoff":
        return True  # la bonne route suffit : l'agent reçoit le message d'Hamza tel quel
    if expect.get("action") == "answer":
        text = fold(decision.answer or "")
        refs = set(REF_IN_TEXT.findall(text))
        if any(ref not in refs for ref in expect.get("must_include", [])):
            return False
        if any(ref in refs for ref in expect.get("must_exclude", [])):
            return False
        return all(fold(s) in text for s in expect.get("contains", []))
    params = decision.params or {}
    # Toutes les contraintes présentes dans l'attendu doivent être satisfaites.
    checks: list[tuple[str, Callable[[Any], bool]]] = [
        ("since", lambda e: since_ok(e, params.get("since"), now)),
        ("ref", lambda e: params.get("ref") == e),
        ("query_contains", lambda e: _contains(params.get("query"), e)),
        ("query_any", lambda e: _contains(params.get("query"), "")),
        ("from_contains", lambda e: _contains(params.get("from"), e)),
        ("subject_contains", lambda e: _contains(params.get("subject"), e)),
        ("text_contains", lambda e: _contains(params.get("text"), e)),
        ("unread", lambda e: params.get("unread") is e),
        ("limit", lambda e: params.get("limit") == e),
        (
            "refs_set",
            lambda e: isinstance(params.get("refs"), list) and set(params["refs"]) == set(e),
        ),
        ("absent", lambda e: all(params.get(k) in (None, "", []) for k in e)),
    ]
    return all(check(expect[key]) for key, check in checks if key in expect)


def _contains(value: Any, expected: str) -> bool:
    """Le mot attendu figure dans la valeur, sans casse ni accents ; "" = valeur non vide."""
    return isinstance(value, str) and bool(value.strip()) and fold(expected) in fold(value)


# --- Note d'une décision ---------------------------------------------------------------------
@dataclass(frozen=True)
class Grade:
    valid: bool  # forme JSON conforme
    route: str  # "answer", nom de capacité, ou "invalide" / "erreur"
    route_ok: bool  # bonne action ou bonne capacité
    ok: bool  # route ET paramètres acceptables
    review: bool = False  # accepté par une alternative marquée « à relire » (non vérifiable)
    # La route de la PREMIÈRE alternative est la route préférée ; les suivantes sont tolérées.
    # Sans cette distinction, une hésitation entre deux routes tolérées reste invisible
    # (revue du 2026-12-10 : E1 alternait show / summarize sans que le score bouge).
    preferred: bool = False


def grade(raw: dict[str, Any] | None, accept: list[dict[str, Any]], now: datetime) -> Grade:
    if raw is None:
        return Grade(False, "erreur", False, False)
    try:
        decision = Decision.model_validate(raw)
    except ValidationError:
        return Grade(False, "invalide", False, False)
    route = route_of(decision)
    route_ok = any(expected_route(e) == route for e in accept)
    matched = [e for e in accept if params_ok(e, decision, now)]
    preferred = bool(accept) and route == expected_route(accept[0])
    review = any(e.get("review") for e in matched)
    return Grade(True, route, route_ok, bool(matched), review, preferred)


def stale_label_suspects(outcomes: dict[str, list[Grade]]) -> list[str]:
    """Garde-fou : cas où TOUS les passages de TOUS les modèles échouent avec la MÊME route.
    Une erreur unanime de modèles différents désigne plus souvent l'étiquette que les
    modèles (leçons A5/A9/H2 et G9) : à revoir par Hamza, jamais corrigé automatiquement."""
    return sorted(
        case
        for case, grades in outcomes.items()
        if grades and not any(g.ok for g in grades) and len({g.route for g in grades}) == 1
    )
