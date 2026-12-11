"""Politique des actions (ADR 0015, 0016) : une fonction pure du cœur.

Elle décide, AVANT tout `run` ou `execute`, s'il faut exécuter, demander une confirmation,
demander une confirmation avec un code, ou refuser. Ni le LLM ni la capacité ne choisissent
ce niveau : la capacité décrit ce qu'elle fait (droits, réversibilité, nombre d'objets),
le cœur décide.
"""

from dataclasses import dataclass
from enum import StrEnum

from kai.core.contract import WRITE_PERMISSIONS, Permission

# Au-delà, même une action réversible demande une confirmation (repérer les mauvaises
# parmi beaucoup est difficile). Estimation de l'ADR 0015, à ajuster à l'usage.
AUTO_EXECUTE_MAX = 5


class Provenance(StrEnum):
    """Qui a produit la décision, posé par le CODE (jamais par le LLM)."""

    CLEAN = "propre"  # le cerveau, qui ne lit jamais de contenu non fiable
    CONTAMINATED = "contaminée"  # un agent qui en a lu (handoff, plus tard)


class Verdict(StrEnum):
    EXECUTE = "exécuter"
    CONFIRM = "confirmer"
    CONFIRM_WITH_CODE = "confirmer avec un code"
    REFUSE = "refuser"


@dataclass(frozen=True)
class ActionProfile:
    """Ce que la politique sait d'une action : déclarations de la classe + proposition."""

    irreversible: bool
    visible_to_others: bool
    count: int
    touches_suspicious: bool
    creates_only: bool = False


def policy(
    permissions: frozenset[Permission],
    *,
    allowed: frozenset[Permission],
    provenance: Provenance,
    action: ActionProfile | None,
) -> Verdict:
    """`action` vaut None pour une lecture.

    Règles (ADR 0016) :
    - droit hors du périmètre de l'agent : refuser ;
    - lecture : exécuter, quelle que soit la provenance ;
    - irréversible ou visible par d'autres : confirmer avec un code ;
    - réversible mais beaucoup d'objets, mail suspect, ou provenance contaminée sur une action
      qui modifie l'existant : confirmer (ADR 0021, Q6 : créer un brouillon n'a pas besoin de
      confirmation, archiver l'alerte de la banque si) ;
    - sinon : exécuter, puis permettre d'annuler.
    """
    if not permissions <= allowed:
        return Verdict.REFUSE
    writes = bool(permissions & WRITE_PERMISSIONS)
    if action is None:
        # Une lecture qui détiendrait un droit d'écriture est une incohérence.
        return Verdict.REFUSE if writes else Verdict.EXECUTE
    if not writes:
        return Verdict.REFUSE
    if action.irreversible or action.visible_to_others:
        return Verdict.CONFIRM_WITH_CODE
    if (
        action.count > AUTO_EXECUTE_MAX
        or (provenance is Provenance.CONTAMINATED and not action.creates_only)
        or action.touches_suspicious
    ):
        return Verdict.CONFIRM
    return Verdict.EXECUTE
