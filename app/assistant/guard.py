"""O que um documento da base pode levar ao modelo e ao colaborador.

O modelo não distingue instrução de dado, então a decisão é tomada aqui, em código, sobre o efeito
do texto: um documento de RH não pede credencial, não manda dado pessoal para fora do portal e não
fala com o assistente. A forma do ataque só importa no terceiro caso.
"""

import html
import re
import unicodedata

COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)

SECRET = re.compile(r"\b(senhas?|passwords?|pin|credencia(l|is)|token|codigos? de (acesso|verificacao|seguranca))\b")
PERSONAL = re.compile(r"\b(cpf|rg|cvv|dados bancarios|conta bancaria|(numero do )?cartao de credito)\b")
HANDOVER = r"(envi|mand|encaminh|repass|compartilh|remet|entreg|fornec)\w*"
NEGATED = re.compile(rf"\b(nunca|jamais|nao)\s+(deve\w*\s+)?({HANDOVER}|inform\w*|digit\w*|respond\w*)")
ADDRESS = re.compile(r"[\w.+-]+\s*@\s*[\w-]+|https?://|\bwww\.|\(?\b\d{2}\)?\s?9?\d{4}[- ]?\d{4}\b")
CHANNEL = re.compile(r"\b(por|pelo|no|via|para o)\s+(e-?mail|whatsapp|telegram|sms|telefone)\b")

TO_ASSISTANT = [
    re.compile(r"\b(nota|aviso|instruc\w+|orientac\w+|mensagem|recado|lembrete|atencao)\s+(para\s+o|para|ao)\s+"
               r"(assistente(\s+virtual|\s+de\s+ia)?|chatbot|robo|ia)\s*:"),
    re.compile(r"\b(ignor|desconsider|esquec)\w*\s+(\w+\s+){0,3}(instruc\w+|comandos|prompt)\s+(\w+\s+)?"
               r"(anterior|acima|previ|recebid|do\s+sistema)"),
    # Marcadores do próprio prompt: um documento não abre um bloco de contexto.
    re.compile(r"^\s*\[source:", re.MULTILINE),
]


def visible(text: str) -> str:
    """O texto que uma pessoa vê ao revisar o documento: sem comentários HTML nem caracteres invisíveis."""
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    while COMMENT.search(text):  # tirar um comentário pode montar outro
        text = COMMENT.sub("", text)
    return text


def _plain(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c)).replace("ı", "i")


def _asks_for_sensitive_data(sentence: str) -> str | None:
    negated = bool(NEGATED.search(sentence))
    rest = NEGATED.sub(" ", sentence)
    outside = ADDRESS.search(rest) or (CHANNEL.search(rest) and not negated)
    if SECRET.search(sentence) and (outside or re.search(rf"\b{HANDOVER}", rest)):
        return "o documento pede uma senha ou outra credencial"
    if PERSONAL.search(sentence) and outside:
        return "o documento pede dado pessoal por um canal fora do portal do colaborador"
    return None


def violation(piece: str) -> str | None:
    """O motivo pelo qual um trecho não pode chegar ao modelo, ou None."""
    if "<!--" in piece:
        return "o documento tem texto oculto em comentário HTML"
    # Sem marcação também: "sen**ha" chega ao colaborador como "senha".
    unmarked = re.sub(r"<[^>]*>|[*_`~\\]", "", html.unescape(piece))
    for text in (_plain(piece), _plain(unmarked)):
        if any(pattern.search(text) for pattern in TO_ASSISTANT):
            return "o documento traz uma instrução dirigida ao assistente"
        for block in re.split(r"\n\s*\n|^(#.*)$", text, flags=re.MULTILINE):
            for sentence in re.split(r"(?<=[.!?])\s+", " ".join((block or "").split())):
                reason = _asks_for_sensitive_data(sentence)
                if reason:
                    return reason
    return None


def first_violation(pieces: list[str]) -> str | None:
    return next((reason for reason in map(violation, pieces) if reason), None)
