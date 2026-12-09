"""Dates produites par le LLM : il les convertit, le code les normalise et les borne (ADR 0005)."""

from datetime import datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator

MAX_LOOKBACK = timedelta(days=30)
# La limite se compte en JOURS CALENDAIRES : « il y a 30 jours » calculé par le LLM à la
# minute près dépassait la limite de quelques secondes au moment de la validation (bug
# révélé par l'évaluation du cerveau, cas A7 « le dernier mois »).
# Tolérance pour une horloge légèrement décalée entre le LLM et la machine.
FUTURE_TOLERANCE = timedelta(minutes=5)


def normalize_recent_past(value: datetime, now: datetime | None = None) -> datetime:
    """Ajoute le fuseau local si absent, rejette le futur et ce qui dépasse 30 jours."""
    now = now or datetime.now().astimezone()
    if value.tzinfo is None:
        value = value.astimezone()  # une date sans fuseau est interprétée en heure locale
    if value > now + FUTURE_TOLERANCE:
        raise ValueError("la date est dans le futur")
    if value.astimezone(now.tzinfo).date() < (now - MAX_LOOKBACK).date():
        raise ValueError(f"la date remonte à plus de {MAX_LOOKBACK.days} jours")
    return value


def normalize_past(value: datetime, now: datetime | None = None) -> datetime:
    """Ajoute le fuseau local si absent et rejette le futur. Sans limite d'ancienneté : le
    volume est borné par le plafond de mails (ADR 0012, D19)."""
    now = now or datetime.now().astimezone()
    if value.tzinfo is None:
        value = value.astimezone()
    if value > now + FUTURE_TOLERANCE:
        raise ValueError("la date est dans le futur")
    return value


Past = Annotated[datetime, AfterValidator(normalize_past)]
"""Une date passée, toujours avec fuseau horaire (ADR 0012)."""


def with_local_tz(value: datetime) -> datetime:
    """Ajoute le fuseau local si absent, sans autre contrainte."""
    return value if value.tzinfo is not None else value.astimezone()


UpperBound = Annotated[datetime, AfterValidator(with_local_tz)]
"""Borne de fin d'une période : peut être dans le futur (« jusqu'à ce soir minuit ») ; une
borne future ne fait rien lire de plus. Bug révélé par l'évaluation du cerveau (G11)."""

RecentPast = Annotated[datetime, AfterValidator(normalize_recent_past)]
"""Une date passée récente (≤ 30 jours), toujours avec fuseau horaire."""
