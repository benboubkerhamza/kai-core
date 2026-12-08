"""Source de FAUX mails, pour développer sans compte réel (ADR 0002 : données de test uniquement).

Les mails sont stockés au FORMAT MICROSOFT GRAPH (HTML, champs Graph) et passent par la même
étape de préparation que les futurs vrais mails (ADR 0007). Seule différence : la date est
relative (`hours_ago`), pour que la boîte reste toujours dans la fenêtre des 30 jours.
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

from kai.capabilities.mail.graph import GraphMessage
from kai.capabilities.mail.models import Email
from kai.capabilities.mail.preprocess import email_from_graph


def _local_now() -> datetime:
    return datetime.now().astimezone()


def graph_message_from_fixture(entry: dict[str, Any], now: datetime) -> GraphMessage:
    """Transforme une entrée de fixture (format Graph + `hours_ago`) en message Graph."""
    data = {key: value for key, value in entry.items() if key != "hours_ago"}
    data["receivedDateTime"] = (now - timedelta(hours=float(entry["hours_ago"]))).isoformat()
    return GraphMessage.model_validate(data)


class FakeMailSource:
    def __init__(
        self, fixture: Path | None = None, *, clock: Callable[[], datetime] = _local_now
    ) -> None:
        if fixture is None:
            text = files(__package__).joinpath("fake_inbox.json").read_text(encoding="utf-8")
        else:
            text = fixture.read_text(encoding="utf-8")
        self._entries: list[dict[str, Any]] = json.loads(text)
        self._clock = clock

    def list_since(self, since: datetime) -> list[Email]:
        now = self._clock()
        mails = [email_from_graph(graph_message_from_fixture(e, now)) for e in self._entries]
        return sorted(
            (mail for mail in mails if mail.received_at >= since),
            key=lambda mail: mail.received_at,
            reverse=True,
        )
