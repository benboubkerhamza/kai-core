"""Dates produites par le LLM : il les convertit, le code les normalise et les borne (ADR 0005)."""

from datetime import datetime, timedelta
from typing import Annotated

from pydantic import AfterValidator

MAX_LOOKBACK = timedelta(days=30)
# Tolérance pour une horloge légèrement décalée entre le LLM et la machine.
FUTURE_TOLERANCE = timedelta(minutes=5)


def normalize_recent_past(value: datetime, now: datetime | None = None) -> datetime:
    """Ajoute le fuseau local si absent, rejette le futur et ce qui dépasse 30 jours."""
    now = now or datetime.now().astimezone()
    if value.tzinfo is None:
        value = value.astimezone()  # une date sans fuseau est interprétée en heure locale
    if value > now + FUTURE_TOLERANCE:
        raise ValueError("la date est dans le futur")
    if value < now - MAX_LOOKBACK:
        raise ValueError(f"la date remonte à plus de {MAX_LOOKBACK.days} jours")
    return value


RecentPast = Annotated[datetime, AfterValidator(normalize_recent_past)]
"""Une date passée récente (≤ 30 jours), toujours avec fuseau horaire."""
