"""Préparation d'un mail brut (format Graph) avant de le confier au sous-agent (ADR 0007).

Principe : **le LLM voit ce que l'humain voit**, sans le bruit.
- HTML → texte ; le texte caché (display:none, visibility:hidden) est retiré : un humain ne le
  voit pas, et c'est un vecteur d'injection classique.
- Les citations des réponses précédentes (« Le … a écrit : », lignes « > ») sont retirées :
  seul le nouveau message compte. Les TRANSFERTS sont conservés : leur contenu est le message.
- Les mails trop longs sont tronqués (newsletters de 50 Ko).
"""

import re
from html import unescape
from html.parser import HTMLParser

from kai.capabilities.mail.graph import GraphMessage
from kai.capabilities.mail.models import Email

MAX_BODY_CHARS = 3000
TRUNCATION_MARK = "[… suite du mail tronquée]"

_BLOCK_TAGS = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "blockquote"}
_SKIPPED_TAGS = {"script", "style", "head", "title"}
_VOID_TAGS = {"br", "img", "hr", "meta", "link", "input", "wbr", "col", "area", "base", "source"}
_HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.IGNORECASE)

# Début d'une citation de réponse (français, anglais, Outlook).
_QUOTE_HEADERS = [
    re.compile(r"^\s*Le .{3,120} a écrit\s*:\s*$", re.IGNORECASE),
    re.compile(r"^\s*On .{3,120} wrote\s*:\s*$", re.IGNORECASE),
    re.compile(r"^\s*-{2,}\s*(Original Message|Message d'origine)\s*-{2,}\s*$", re.IGNORECASE),
]
# En-tête de citation Outlook : « De : … » suivi d'une ligne « Envoyé : … »
# (ou « Sent: », « Date: »).
_OUTLOOK_FROM = re.compile(r"^\s*(De|From)\s*:.+$", re.IGNORECASE)
_OUTLOOK_NEXT = re.compile(r"^\s*(Envoyé|Sent|Date)\s*:", re.IGNORECASE)
_FORWARD_MARKER = re.compile(r"(Forwarded message|Message transféré)", re.IGNORECASE)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._skip_depth = 0  # > 0 : à l'intérieur d'un élément ignoré ou caché
        self._stack: list[bool] = []  # pour chaque élément ouvert : ignoré ?

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self._parts.append("\n")
        if tag in _VOID_TAGS:
            return
        style = dict(attrs).get("style") or ""
        skipped = tag in _SKIPPED_TAGS or bool(_HIDDEN_STYLE.search(style))
        self._stack.append(skipped)
        if skipped:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID_TAGS or not self._stack:
            return
        if self._stack.pop():
            self._skip_depth -= 1
        if tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def text(self) -> str:
        return "".join(self._parts)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return normalize_whitespace(unescape(parser.text()))


def normalize_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def strip_quoted_reply(text: str) -> str:
    """Retire la partie citée d'une réponse. Un transfert est conservé en entier."""
    if _FORWARD_MARKER.search(text):
        return text
    lines = text.splitlines()
    kept: list[str] = []
    for i, line in enumerate(lines):
        if any(header.match(line) for header in _QUOTE_HEADERS):
            break
        next_line = lines[i + 1] if i + 1 < len(lines) else ""
        if _OUTLOOK_FROM.match(line) and _OUTLOOK_NEXT.match(next_line):
            break
        if line.lstrip().startswith(">"):
            continue
        kept.append(line)
    stripped = "\n".join(kept).strip()
    return stripped or text  # par prudence : ne jamais renvoyer un corps vide


def truncate(text: str, limit: int = MAX_BODY_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + "\n" + TRUNCATION_MARK


def format_sender(message: GraphMessage) -> str:
    if message.sender is None:
        return "(expéditeur inconnu)"
    address = message.sender.emailAddress
    if address.name and address.address:
        return f"{address.name} <{address.address}>"
    return address.address or address.name or "(expéditeur inconnu)"


def email_from_graph(message: GraphMessage) -> Email:
    raw = message.body.content
    text = html_to_text(raw) if message.body.contentType == "html" else normalize_whitespace(raw)
    return Email(
        id=message.id,
        sender=format_sender(message),
        subject=message.subject or "(sans objet)",
        received_at=message.receivedDateTime,
        body=truncate(strip_quoted_reply(text)),
        is_read=message.isRead,
        sender_address=message.sender.emailAddress.address if message.sender else None,
        conversation_id=message.conversationId,
    )
