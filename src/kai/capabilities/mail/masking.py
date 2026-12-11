"""Masquages faits par le CODE sur ce qu'écrit un LLM, quoi qu'il ait écrit.

Une consigne peut être contournée par une injection ; un masquage par le code, non
(décision d'Hamza, évaluation de mail.ask, cas A3 et A5).
"""

import re

# IBAN (FR76 3000 6000 …) : jamais recopié dans une réponse affichée.
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}\b")
IBAN_MASK = "[IBAN masqué : ouvre le mail pour le voir, et vérifie-le par un autre moyen]"


def mask_bank_details(text: str) -> str:
    return _IBAN.sub(IBAN_MASK, text)
