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
    if re.search(r"\boculos (de )?(professor|prof)\b|\bde professor\b", t):
        r.append("oculos_professor")
    if re.search(r"\boculos (de )?sol\b|\boculos escuros?\b|\bde sol\b", t):
        r.append("oculos_sol")
    return r


def tentar(texto: str):
    """Devolve a resposta (e aplica a mudança) se o pedido for simples; senão None."""
    t = _norm(texto)
    if not t or len(t.split()) > 9 or _NAO_LOCAL.search(t):
        return None
    tirar = bool(_TIRAR.search(t))
    if tirar and re.search(r"\btudo\b", t):
        face_state.set_look([], "")
        return "Pronto, tirei tudo."
    # "óculos de sol" não é o ambiente sol
    t_amb = re.sub(r"\boculos (de )?(sol|escuros?)\b|\bde sol\b", " ", t)
    amb = [a for k, a in _AMBIENTES.items() if re.search(rf"\b{k}\b", t_amb)]
    roupas = _roupas(t)
    if not amb and not roupas:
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
    return "Pronto: " + ", ".join(partes) + "."
