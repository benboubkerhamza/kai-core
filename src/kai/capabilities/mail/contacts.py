"""Trouver un destinataire par son nom (D30, ADR 0020), par le CODE, sans LLM.

Les candidats sont les personnes à qui Hamza a ÉCRIT (mails envoyés), jamais les simples
expéditeurs : n'importe qui peut s'afficher « Hamza Benboubker » avec une autre adresse
(usurpation du nom affiché).

Recherche tolérante : sans accents, casse, espaces ni ponctuation, plus une tolérance aux
fautes de frappe (« Ben Bouker » trouve « Benboubker »).
"""

import re
from difflib import SequenceMatcher

from kai.capabilities.mail.models import Contact
from kai.capabilities.mail.query import fold

MAX_CANDIDATES = 10
SIMILARITY = 0.85  # au-delà, deux écritures sont tenues pour le même nom

_EMAIL = re.compile(r"^[^@\s<>\"']+@[^@\s<>\"']+\.[a-z0-9-]{2,}$", re.IGNORECASE)


def is_address(text: str) -> bool:
    return bool(_EMAIL.match(text.strip()))


def compact(text: str) -> str:
    """« Hamza Ben-Bouker » → « hamzabenbouker »."""
    return re.sub(r"[^a-z0-9]", "", fold(text))


def _forms(contact: Contact) -> list[str]:
    local = contact.address.split("@", 1)[0]
    return [form for form in (compact(contact.name), compact(local)) if form]


def name_matches(query: str, contact: Contact) -> bool:
    wanted = compact(query)
    if not wanted:
        return False
    for form in _forms(contact):
        if wanted in form or SequenceMatcher(None, wanted, form).ratio() >= SIMILARITY:
            return True
    return False


def unique_contacts(contacts: list[Contact]) -> list[Contact]:
    """Une entrée par adresse (la plus récente), du plus récent au plus ancien."""
    latest: dict[str, Contact] = {}
    for contact in contacts:
        key = contact.address.casefold()
        if key not in latest or contact.last_sent > latest[key].last_sent:
            latest[key] = contact
    return sorted(latest.values(), key=lambda c: c.last_sent, reverse=True)


def find_contacts(query: str, contacts: list[Contact]) -> list[Contact]:
    return [c for c in unique_contacts(contacts) if name_matches(query, c)]
