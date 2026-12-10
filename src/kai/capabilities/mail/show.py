"""Capacité `mail.show` : afficher un mail de la session (ADR 0010 révision 1, ADR 0011).

Une FONCTION, pas un sous-agent : aucun LLM. Le mail est désigné :
- par son identifiant (`m2`), résolu dans la table de la session ;
- ou par les MOTS d'Hamza (« SNCF », « facture »), cherchés PAR LE CODE dans l'expéditeur et
  l'objet des mails de la session (option C1). Une recherche de texte ne peut pas être
  « convaincue » par un mail piégé ; un expéditeur qui usurpe un nom apparaît parmi les
  candidats, affichés à Hamza.

Rien n'est relu dans la boîte : seuls les mails déjà affichés dans la session sont cherchés.
Le cerveau n'apprend que le nombre de résultats et leurs identifiants (`Ref`), jamais le texte.
"""

import unicodedata

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kai.capabilities.mail.models import Email
from kai.core.contract import (
    REF_PATTERN,
    Capability,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Ref,
    SafeFacts,
)
from kai.core.objects import ObjectStore, SessionObject
from kai.core.safety import single_line

MAX_CANDIDATES = 10


class MailShowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str | None = Field(
        default=None,
        pattern=REF_PATTERN,
        description="Identifiant de session d'un mail déjà affiché (m1, m2…).",
    )
    query: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
        description=(
            "Mots d'Hamza désignant le mail par son expéditeur ou son objet "
            "(ex. « SNCF », « Paul », « facture »). À utiliser quand il ne donne pas "
            "d'identifiant."
        ),
    )

    @model_validator(mode="after")
    def _exactly_one(self) -> MailShowInput:
        if (self.ref is None) == (self.query is None):
            raise ValueError("donner soit ref, soit query (exactement un des deux)")
        return self


class MailShowFacts(SafeFacts):
    """Ce que le cerveau apprend : combien de mails correspondent, et lesquels."""

    matches: int
    refs: list[Ref]


class MailShow(Capability[MailShowInput]):
    name = "mail.show"
    description = (
        "Pour OUVRIR UN mail en ENTIER (l'original : expéditeur, objet, date, texte complet), "
        "par exemple quand Hamza veut voir le message lui-même ou vérifier un résumé : "
        "« ouvre m3 », « montre-moi le mail de Léa », « affiche le message complet ». Le mail "
        "est désigné par son identifiant (ref : m1, m2…) ou, à défaut, par les mots d'Hamza "
        "sur son expéditeur ou son objet (query). Pour savoir DE QUOI parle un mail ou ce "
        "qu'il demande : mail.ask ou mail.summarize, pas mail.show."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailShowInput

    def __init__(self, objects: ObjectStore) -> None:
        # Pas de table par défaut : sans la table partagée avec Kai, rien ne serait trouvable.
        self._objects = objects

    def run(self, params: MailShowInput) -> CapabilityResult:
        if params.ref is not None:
            obj = self._objects.get(params.ref)
            if obj is None or not _is_mail(obj):
                return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
            return _shown([obj])
        return self._search(params.query or "")  # query présent : garanti par MailShowInput

    def _search(self, query: str) -> CapabilityResult:
        mails = [o for o in self._objects.of_kind("mail") if _is_mail(o)]
        if not mails:
            return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
        found = [o for o in mails if matches(query, o.payload)]
        if not found:
            shown_query = single_line(query)
            display = (
                f"Aucun des {len(mails)} mail(s) de cette session ne correspond à "
                f"« {shown_query} » (recherche dans l'expéditeur et l'objet). "
                "Fais un résumé d'une autre période, ou donne l'identifiant (m1, m2…)."
            )
            return CapabilityResult(display=display, facts=MailShowFacts(matches=0, refs=[]))
        if len(found) == 1:
            return _shown(found)
        lines = [f"{len(found)} mails correspondent à « {single_line(query)} » :"]
        lines += [f"  • {_label(o)}" for o in found[:MAX_CANDIDATES]]
        if len(found) > MAX_CANDIDATES:
            lines.append(f"  … et {len(found) - MAX_CANDIDATES} autre(s). Précise ta demande.")
        lines.append("Lequel veux-tu voir ? Donne son identifiant.")
        facts = MailShowFacts(matches=len(found), refs=[Ref(o.ref) for o in found])
        return CapabilityResult(display="\n".join(lines), facts=facts)


# --- Recherche par le code --------------------------------------------------------------
def _fold(text: str) -> str:
    """Minuscules, sans accents : « Référence » ≈ « reference »."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def matches(query: str, mail: Email) -> bool:
    """Vrai si TOUS les mots de la requête apparaissent dans l'expéditeur ou l'objet."""
    haystack = _fold(f"{mail.sender} {mail.subject}")
    words = [w for w in _fold(query).split() if len(w) >= 2]
    return bool(words) and all(word in haystack for word in words)


# --- Rendu (par le code) ------------------------------------------------------------------
def _is_mail(obj: SessionObject) -> bool:
    return obj.kind == "mail" and isinstance(obj.payload, Email)


def _label(obj: SessionObject) -> str:
    mail: Email = obj.payload
    return f"[{obj.ref}] {single_line(mail.sender)} — {single_line(mail.subject)}"


def _shown(found: list[SessionObject]) -> CapabilityResult:
    obj = found[0]
    facts = MailShowFacts(matches=1, refs=[Ref(obj.ref)])
    return CapabilityResult(display=render_mail(obj.ref, obj.payload), facts=facts)


def render_mail(ref: str, mail: Email) -> str:
    return "\n".join(
        [
            f"[{ref}] {single_line(mail.subject)}",
            f"De : {single_line(mail.sender)}",
            f"Reçu le : {mail.received_at:%d/%m/%Y à %H:%M}",
            "",
            mail.body,
        ]
    )
