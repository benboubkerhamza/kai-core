"""Capacité `mail.search` : la barre de recherche d'Outlook (ADR 0012).

Une FONCTION, pas un sous-agent : aucun LLM. Elle applique une requête typée à la boîte
(Graph, ou fausse source), liste les mails trouvés et leur donne un identifiant de session
(`m1`…), pour que `mail.show` ou `mail.summarize` puissent ensuite les désigner.
"""

from kai.capabilities.mail.capability import register_listed
from kai.capabilities.mail.models import Email, MailAuthError, MailSource, MailSourceError
from kai.capabilities.mail.query import MailQuery, describe
from kai.core.contract import (
    Capability,
    CapabilityResult,
    ErrorCode,
    Nature,
    Permission,
    Ref,
    SafeFacts,
)
from kai.core.objects import ObjectStore
from kai.core.safety import single_line

DEFAULT_LIMIT = 50  # une liste sans limite demandée affiche au plus 50 mails


class MailSearchFacts(SafeFacts):
    """Ce que le cerveau apprend : combien de mails, et lesquels (identifiants seulement)."""

    matches: int
    refs: list[Ref]
    truncated: bool


class MailSearch(Capability[MailQuery]):
    name = "mail.search"
    description = (
        "Pour VOIR PLUSIEURS mails : les cherche dans la boîte et les LISTE (expéditeur, "
        "objet, date, lu ou non), comme la barre de recherche d'Outlook, par période, "
        "expéditeur, mot de l'objet, non lus, nombre. Ex. « liste… », « cherche… », « tous les "
        "mails de la SNCF », « montre-moi mes mails non lus ». Pour lire UN mail : mail.show ; "
        "pour comprendre ou résumer : mail.summarize."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailQuery

    def __init__(self, source: MailSource, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: MailQuery) -> CapabilityResult:
        query = params if params.limit else params.model_copy(update={"limit": DEFAULT_LIMIT})
        try:
            mails = self._source.find(query)
        except MailAuthError:
            return CapabilityResult(display="", error=ErrorCode.AUTH_EXPIRED)
        except MailSourceError:
            return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)

        refs = register_listed(self._objects, mails)
        truncated = params.limit is None and len(mails) >= DEFAULT_LIMIT
        facts = MailSearchFacts(
            matches=len(mails), refs=[Ref(refs[m.id]) for m in mails], truncated=truncated
        )
        return CapabilityResult(
            display=render_list(describe(params), mails, refs, truncated), facts=facts
        )


def _line(ref: str, mail: Email) -> str:
    state = " · non lu" if mail.is_read is False else ""
    return (
        f"  • [{ref}] {mail.received_at:%d/%m %H:%M} — {single_line(mail.sender)} — "
        f"{single_line(mail.subject)}{state}"
    )


def render_list(label: str, mails: list[Email], refs: dict[str, str], truncated: bool) -> str:
    if not mails:
        return f"{label} : aucun mail."
    lines = [f"{label} : {len(mails)} mail(s)."]
    lines += [_line(refs[m.id], m) for m in mails]
    if truncated:
        lines.append(f"Seuls les {DEFAULT_LIMIT} plus récents sont listés : précise la recherche.")
    return "\n".join(lines)
