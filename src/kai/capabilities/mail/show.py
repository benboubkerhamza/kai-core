"""Capacité `mail.show` : afficher un mail désigné par son identifiant (ADR 0010, 0011).

Une FONCTION, pas un sous-agent : aucun LLM, rien à raisonner. Elle résout l'identifiant
(`m2`) dans la table de la session et affiche le mail préparé par le canal `display`, qui
va directement à Hamza (nettoyé par le cœur) sans passer par le cerveau.
"""

from pydantic import BaseModel, ConfigDict, Field

from kai.capabilities.mail.models import Email
from kai.core.contract import Capability, CapabilityResult, ErrorCode, Nature, Permission
from kai.core.objects import REF_PATTERN, ObjectStore
from kai.core.safety import single_line


class MailShowInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(
        pattern=REF_PATTERN,
        description="Identifiant de session d'un mail déjà affiché à Hamza (m1, m2…).",
    )


class MailShow(Capability[MailShowInput]):
    name = "mail.show"
    description = (
        "Affiche à Hamza un mail déjà listé, désigné par son identifiant (m1, m2…) : "
        "expéditeur, objet, date et contenu. À utiliser quand Hamza veut voir, ouvrir ou "
        "détailler un mail précis, ou savoir qui l'a envoyé."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailShowInput

    def __init__(self, objects: ObjectStore) -> None:
        # Pas de table par défaut : sans la table partagée avec Kai, aucun identifiant
        # affiché ne serait résoluble.
        self._objects = objects

    def run(self, params: MailShowInput) -> CapabilityResult:
        obj = self._objects.get(params.ref)
        if obj is None or obj.kind != "mail" or not isinstance(obj.payload, Email):
            return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
        return CapabilityResult(display=render_mail(params.ref, obj.payload))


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
