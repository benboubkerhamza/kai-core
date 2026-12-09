"""Garde-fous transverses du cœur : affichage sûr et journalisation sans contenu.

Ces règles sont appliquées par le CŒUR, pour toutes les capacités : elles ne dépendent pas
de la discipline de chaque capacité (revue du 2026-12-09, I1 et I5).
"""

import os
import re
import traceback

# Caractères de contrôle C0 (sauf saut de ligne), DEL, C1, et contrôles bidirectionnels
# Unicode. Ils permettent, dans un terminal, d'effacer l'écran, de réécrire des lignes,
# de créer de faux liens ou d'écrire dans le presse-papiers (séquences ESC / OSC).
_UNSAFE_CHARS = re.compile("[\x00-\x09\x0b-\x1f\x7f-\x9f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
_LINE_BREAKS = re.compile("[\r\n\u0085\u2028\u2029]+")


def sanitize_display(text: str) -> str:
    """Rend un texte affichable sans risque dans un terminal. Les sauts de ligne restent."""
    text = text.replace("\r\n", "\n").replace("\t", "    ")
    return _UNSAFE_CHARS.sub("", text)


def single_line(text: str) -> str:
    """Pour un champ venu de l'extérieur (sujet, expéditeur, résumé d'un mail) : une seule
    ligne, pour qu'il ne puisse pas imiter une ligne de Kai (« Kai > … »)."""
    return _LINE_BREAKS.sub(" ", text).strip()


def describe_exception(exc: BaseException) -> str:
    """Type et emplacement d'une exception, SANS son message.

    Le message peut contenir du contenu de mail (ex. `input_value=…` d'une erreur Pydantic) :
    il ne doit pas aller dans les logs (règle 7).
    """
    frames = traceback.extract_tb(exc.__traceback__)
    if not frames:
        return type(exc).__name__
    last = frames[-1]
    return f"{type(exc).__name__} à {os.path.basename(last.filename)}:{last.lineno} ({last.name})"
