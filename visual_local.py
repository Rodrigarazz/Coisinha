"""Pedidos simples de roupa e ambiente tratados em local (sem Gemini).

O modelo leve às vezes diz "Coloquei o gorro!" sem chamar a ferramenta. Para frases curtas e claras
("põe neve", "tira o gorro", "agora óculos de sol") fazemos isto aqui, de forma fiável e sem gastar tokens.
Frases com fases/tempo ("depois", "durante 5 segundos"...) ou mais complicadas seguem para o Gemini.
"""
import re
import unicodedata

import face_state

_NAO_LOCAL = re.compile(r"\b(depois|a seguir|no fim|segundos?|minutos?|enquanto|se |quando|porque|como |o que|qual)\b|\?")
_TIRAR = re.compile(r"\b(tira|tirar|retira|retirar|remove|remover|sem|desliga|para com|pára com|para a)\b")
_AMBIENTES = {"neve": "neve", "chuva": "chuva", "sol": "sol", "noite": "noite"}


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").strip()


def _roupas(t: str) -> list[str]:
    r = []
    if re.search(r"\bgorro\b", t):
        r.append("gorro")
    sol = re.search(r"\boculos (de |do |da )?(sol|escuros?)\b|\bde sol\b", t)
    prof = re.search(r"\boculos (de |do |da )?(professor|prof)\b|\bde professor\b", t)
    if sol:
        r.append("oculos_sol")
    if prof or (not sol and re.search(r"\boculos\b", t)):   # "óculos" simples = os de professor
        r.append("oculos_professor")
    return r


_EXPRESSOES = {
    "pensa": r"pensativ[oa]|pensar|a pensar|pensa",
    "falar": r"a falar|falar|fala",
    "sorriso": r"sorri\w*|feliz|contente",
    "dormir": r"dorm\w+|sono",
    "musica": r"musica",
    "surpresa": r"surpres[oa]|surpreendid[oa]",
    "preocupado": r"preocupad[oa]",
    "confuso": r"confus[oa]",
    "bocejo": r"bocej\w+",
    "pisca": r"pisca\w*",
    "orgulho": r"orgulhos[oa]|orgulho",
    "foco": r"foco|concentrad[oa]",
    "ouvir": r"a ouvir|ouvir",
    "alerta": r"alerta",
}
_VERBO_EXPR = re.compile(r"\b(poe|mete|faz|coloca|quero|agora|cara|sorri|dorme|boceja|pisca|fica|ficar)\b")


def _expressao(t: str):
    if not _VERBO_EXPR.search(t) or _TIRAR.search(t):
        return None
    for est, pad in _EXPRESSOES.items():
        if re.search(rf"\b({pad})\b", t):
            return est
    return None


def tentar(texto: str):
    """Devolve a resposta (e aplica a mudança) se o pedido for simples; senão None."""
    t = _norm(texto)
    if not t or len(t.split()) > 9 or _NAO_LOCAL.search(t):
        return None
    if re.search(r"\b(volta|voltar|sai|fecha)\b.*\b(cara|cena|ecra)\b|\bcara normal\b", t):
        face_state.set_cena("")
        return "Voltei à cara."
    if re.search(r"\btenho (um|uma) (trabalho|teste|exame|ficha|apresentacao)\b", t):
        face_state.set_look(["oculos_professor"], None)
        face_state.set_cena("estudo")
        return "Modo estudo ligado. Diz-me o que tens de fazer e organizamos."
    cenas = [("impressora|impressao", "impressora", "A mostrar a impressora (ainda sem a Bambu ligada, é só o ecrã)."),
             ("email|e-mail|caixa de entrada|linkedin", "email", "A mostrar a caixa de entrada (ainda sem leitura de e-mail ligada, é só o ecrã)."),
             ("mecanica|oficina", "mecanica", "A mostrar a mecânica."),
             ("modo estudo", "estudo", "Modo estudo ligado.")]
    if re.search(r"\b(mostra|abre|poe|vai para|como esta|ve)\b", t):
        for padrao, nome, resp in cenas:
            if re.search(rf"\b({padrao})\b", t):
                face_state.set_cena(nome)
                return resp
    tirar = bool(_TIRAR.search(t))
    if tirar and re.search(r"\btudo\b", t):
        face_state.set_look([], "")
        return "Pronto, tirei tudo."
    # "óculos de sol" não é o ambiente sol
    t_amb = re.sub(r"\boculos (de )?(sol|escuros?)\b|\bde sol\b", " ", t)
    amb = [a for k, a in _AMBIENTES.items() if re.search(rf"\b{k}\b", t_amb)]
    roupas = _roupas(t)
    expr = None if (tirar or "oculos" in t_amb) else _expressao(t)
    if not amb and not roupas and not expr:
        return None
    if len(amb) > 1:
        return None
    atuais = list(face_state._look["roupa"])
    partes = []
    if roupas:
        novas = [r for r in atuais if r not in roupas] if tirar else atuais + [r for r in roupas if r not in atuais]
        # só um tipo de óculos de cada vez
        if not tirar:
            for r in roupas:
                if r.startswith("oculos"):
                    novas = [x for x in novas if not x.startswith("oculos") or x == r]
        face_state.set_look(novas, None)
        partes.append(("sem " if tirar else "") + " e ".join(r.replace("_", " ") for r in roupas))
    if amb:
        face_state.set_look(None, "" if tirar else amb[0])
        partes.append(("sem " if tirar else "") + amb[0])
    if expr:
        face_state.set_face(expr, 8.0, _forcar=True)
        partes.append("cara " + expr)
    return "Pronto: " + ", ".join(partes) + "."
