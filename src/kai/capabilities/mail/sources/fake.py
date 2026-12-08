"""Source de FAUX mails, pour développer sans compte réel (ADR 0002 : données de test uniquement).

Les dates sont relatives à « maintenant » (`hours_ago`), pour que la boîte reste toujours
dans la fenêtre des 30 jours.
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path

from kai.capabilities.mail.models import Email


def _local_now() -> datetime:
    return datetime.now().astimezone()


class FakeMailSource:
    def __init__(
        self, fixture: Path | None = None, *, clock: Callable[[], datetime] = _local_now
    ) -> None:
        if fixture is None:
            text = files(__package__).joinpath("fake_inbox.json").read_text(encoding="utf-8")
        else:
            text = fixture.read_text(encoding="utf-8")
        self._entries: list[dict[str, str | float]] = json.loads(text)
        self._clock = clock

    def list_since(self, since: datetime) -> list[Email]:
        now = self._clock()
        mails = [
            Email(
                id=str(entry["id"]),
                sender=str(entry["sender"]),
                subject=str(entry["subject"]),
                received_at=now - timedelta(hours=float(entry["hours_ago"])),
                body=str(entry["body"]),
            )
            for entry in self._entries
        ]
        return sorted(
            (mail for mail in mails if mail.received_at >= since),
            key=lambda mail: mail.received_at,
            reverse=True,
        )
