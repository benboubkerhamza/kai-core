"""Capacité `mail.show` : afficher des mails (ADR 0018, qui fusionne `search` et `show`).

Une FONCTION, pas un sous-agent : aucun LLM. Les mails sont désignés par la sélection
partagée (identifiants de session ou requête sur toute la boîte). La FORME dépend du NOMBRE
de mails trouvés, que le code connaît — pas des mots d'Hamza, que le LLM devrait interpréter :
- 1 à 5 mails : affichés en entier ;
- plus de 5 : la liste, puis « lesquels veux-tu ouvrir ? ».
Les faits (nombre, identifiants dans l'ordre affiché) répondent aussi à « combien ? » et
« est-ce que j'ai… ? » (phrase du cerveau, ADR 0014).
"""

from kai.capabilities.mail.capability import mails_from_session, register_listed
from kai.capabilities.mail.models import Email, MailAuthError, MailSource, MailSourceError
from kai.capabilities.mail.query import MailShowInput, describe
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

FULL_LIMIT = 5  # jusqu'à 5 mails : en entier (ADR 0018)
LIST_LIMIT = 50  # au-delà : une liste d'au plus 50 lignes


class MailShowFacts(SafeFacts):
    """Ce que le cerveau apprend : combien de mails, lesquels (dans l'ordre affiché), et sous
    quelle forme. Jamais leur contenu."""

    matches: int
    refs: list[Ref]
    full: bool  # affichés en entier (sinon, liste)
    truncated: bool  # la liste a été coupée à LIST_LIMIT


class MailShow(Capability[MailShowInput]):
    name = "mail.show"
    description = (
        "Pour VOIR des mails eux-mêmes : « montre », « affiche », « ouvre », « détaille », "
        "« liste », « est-ce que j'ai des mails de… ? », « combien… ? ». Désignés par "
        "identifiants (refs : m1, m2…) ou par une requête sur toute la boîte (période, "
        "expéditeur, objet, texte, non lus, nombre). Le code choisit la forme : 1 à 5 mails en "
        "entier, au-delà la liste. Pour un résumé : mail.summarize ; pour une réponse précise "
        "sur le contenu : mail.ask."
    )
    nature = Nature.FUNCTION
    permissions = frozenset({Permission.MAIL_READ})
    input_model = MailShowInput

    def __init__(self, source: MailSource, objects: ObjectStore) -> None:
        self._source = source
        self._objects = objects

    def run(self, params: MailShowInput) -> CapabilityResult:
        if params.refs:
            found = mails_from_session(self._objects, params.refs)
            if found is None:
                return CapabilityResult(display="", error=ErrorCode.NOT_FOUND)
            mails, label = found, "Mails " + ", ".join(params.refs)
        else:
            query = params.as_query()
            if query.limit is None:
                query = query.model_copy(update={"limit": LIST_LIMIT})
            try:
                mails = self._source.find(query)
            except MailAuthError:
                return CapabilityResult(display="", error=ErrorCode.AUTH_EXPIRED)
            except MailSourceError:
                return CapabilityResult(display="", error=ErrorCode.SOURCE_UNAVAILABLE)
            label = describe(params.as_query())

        refs = register_listed(self._objects, mails)
        full = 0 < len(mails) <= FULL_LIMIT
        truncated = not params.refs and params.limit is None and len(mails) >= LIST_LIMIT
        facts = MailShowFacts(
            matches=len(mails),
            refs=[Ref(refs[m.id]) for m in mails],
            full=full,
            truncated=truncated,
        )
        if not mails:
            return CapabilityResult(display=f"{label} : aucun mail.", facts=facts)
        if full:
            return CapabilityResult(display=render_full(label, mails, refs), facts=facts)
        return CapabilityResult(display=render_list(label, mails, refs, truncated), facts=facts)


# --- Rendu (par le CODE) ------------------------------------------------------------------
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


def render_full(label: str, mails: list[Email], refs: dict[str, str]) -> str:
    separator = "\n\n" + "─" * 40 + "\n"
    body = separator.join(render_mail(refs[m.id], m) for m in mails)
    return f"{label} : {len(mails)} mail(s).\n\n{body}"


def _line(ref: str, mail: Email) -> str:
    state = " · non lu" if mail.is_read is False else ""
    return (
        f"  • [{ref}] {mail.received_at:%d/%m %H:%M} — {single_line(mail.sender)} — "
        f"{single_line(mail.subject)}{state}"
    )


def render_list(label: str, mails: list[Email], refs: dict[str, str], truncated: bool) -> str:
    lines = [f"{label} : {len(mails)} mail(s)."]
    lines += [_line(refs[m.id], m) for m in mails]
    if truncated:
        lines.append(f"Seuls les {LIST_LIMIT} plus récents sont listés : précise la demande.")
    lines.append("Lesquels veux-tu ouvrir ? (ex. « ouvre m3 et m5 »)")
    return "\n".join(lines)
