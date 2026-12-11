"""Source de FAUX mails, pour développer sans compte réel (ADR 0002 : données de test uniquement).

Les mails sont stockés au FORMAT MICROSOFT GRAPH (HTML, champs Graph) et passent par la même
étape de préparation que les futurs vrais mails (ADR 0007). Seule différence : la date est
relative (`hours_ago`), pour que la boîte reste toujours récente. Elle filtre avec le même
modèle de requête que Graph (`apply_query`, ADR 0012).
"""

import json
from collections.abc import Callable
from datetime import datetime, timedelta
from importlib.resources import files
from pathlib import Path
from typing import Any

from kai.capabilities.mail.graph import GraphMessage
from kai.capabilities.mail.models import Contact, DraftContent, Email, MailSourceError
from kai.capabilities.mail.preprocess import email_from_graph
from kai.capabilities.mail.query import MailQuery, apply_query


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
        sent = files(__package__).joinpath("fake_sent.json").read_text(encoding="utf-8")
        self._sent: list[dict[str, Any]] = json.loads(sent)
        self._clock = clock

    def _mails(self, entries: list[dict[str, Any]]) -> list[Email]:
        now = self._clock()
        return [email_from_graph(graph_message_from_fixture(e, now)) for e in entries]

    def find(self, query: MailQuery) -> list[Email]:
        return apply_query(query, self._mails(self._entries))

    # --- Contexte des brouillons (ADR 0020) ----------------------------------------------
    def thread(self, mail: Email) -> list[Email]:
        """Mails reçus et envoyés du même fil."""
        if mail.conversation_id is None:
            return [mail]
        mails = self._mails(self._entries) + self._mails(self._sent)
        return [m for m in mails if m.conversation_id == mail.conversation_id]

    def sent_contacts(self) -> list[Contact]:
        """Les personnes à qui Hamza a écrit (D30)."""
        now = self._clock()
        contacts = []
        for entry in self._sent:
            message = graph_message_from_fixture(entry, now)
            for recipient in message.toRecipients:
                address = recipient.emailAddress
                if address.address:
                    contacts.append(
                        Contact(
                            name=address.name or address.address,
                            address=address.address,
                            last_sent=message.receivedDateTime,
                        )
                    )
        return contacts


class FakeDraftWriter:
    """Écrivain factice, en mémoire : rien ne quitte la machine. Ne sait que créer et
    supprimer un brouillon, comme le vrai (ADR 0020)."""

    def __init__(self) -> None:
        self.drafts: dict[str, DraftContent] = {}
        self._counter = 0

    def create_draft(self, content: DraftContent) -> str:
        self._counter += 1
        draft_id = f"draft-{self._counter}"
        self.drafts[draft_id] = content
        return draft_id

    def delete_draft(self, draft_id: str) -> None:
        if self.drafts.pop(draft_id, None) is None:
            raise MailSourceError("brouillon introuvable")
