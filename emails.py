"""Rascunhos de e-mail com aprovação obrigatória (Fase 1, via B).

Estado: módulo novo. O Coisinha NÃO tem forma de enviar e-mails: só escreve
rascunhos em dados/rascunhos.json (fora do Git). A aprovação (botões no
Telegram) abre o e-mail já preenchido (Gmail na web por defeito; mailto ou Outlook via EMAIL_CLIENTE), e quem
carrega em Enviar és tu. Sem anexos nesta via (o mailto não os suporta).
Pendente (stub): ler/resumir e-mails e enviar por API (via A, se for ativada).
"""
import json
import os
import re
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

FICHEIRO = Path(__file__).parent / "dados" / "rascunhos.json"
_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
_lock = threading.RLock()
_itens: list[dict] = []
_prox = 1
_abrir = webbrowser.open  # substituível nos testes


def _guardar():
    FICHEIRO.parent.mkdir(exist_ok=True)
    tmp = FICHEIRO.with_suffix(".tmp")
    tmp.write_text(json.dumps({"prox": _prox, "itens": _itens}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FICHEIRO)


def carregar():
    global _itens, _prox
    with _lock:
        try:
            d = json.loads(FICHEIRO.read_text(encoding="utf-8"))
            _itens, _prox = d.get("itens", []), int(d.get("prox", 1))
        except (OSError, ValueError):
            _itens, _prox = [], 1


def _limpa(s: str, n: int) -> str:
    return re.sub(r"[\r\n]+", " ", str(s or "")).strip()[:n]  # sem quebras: evita injeção de cabeçalhos


def preview(r: dict) -> str:
    return (f"✉️ Rascunho #{r['id']} (NÃO enviado)\nPara: {r['para']}\nAssunto: {r['assunto']}\n\n{r['corpo']}\n\n"
            "Aprovar = abre o teu e-mail preenchido; tu carregas em Enviar.")


def _mailto(r: dict) -> str:
    return f"mailto:{quote(r['para'])}?subject={quote(r['assunto'])}&body={quote(r['corpo'])}"


def _url(r: dict) -> str:
    """Link que abre o e-mail preenchido. EMAIL_CLIENTE no .env: gmail (defeito), outlook ou mailto."""
    cliente = os.getenv("EMAIL_CLIENTE", "gmail").strip().lower()
    q = f"to={quote(r['para'])}&subject={quote(r['assunto'])}&body={quote(r['corpo'])}"
    if cliente == "mailto":
        return _mailto(r)
    if cliente == "outlook":
        return f"https://outlook.live.com/mail/0/deeplink/compose?{q}"
    conta = os.getenv("GMAIL_AUTHUSER", "").strip()  # 0, 1, 2... se tiveres várias contas Google
    extra = f"&authuser={quote(conta)}" if conta else ""
    return f"https://mail.google.com/mail/?view=cm&fs=1&{q.replace('subject=', 'su=')}{extra}"


def _decidir(rid: int, aprovado: bool):
    with _lock:
        r = next((x for x in _itens if x["id"] == rid), None)
        if not r or r["estado"] != "pendente":
            return
        r["estado"] = "aprovado" if aprovado else "descartado"
        _guardar()
    if aprovado:
        _abrir(_url(r))
        import telegram_bot
        telegram_bot.enviar(f"Abri o rascunho #{rid} no teu e-mail. Carrega em Enviar lá.")


def pedir_aprovacao(r: dict) -> bool:
    import telegram_bot
    if not telegram_bot.ativo:
        return False
    telegram_bot.pedir_aprovacao(preview(r), lambda ok, rid=r["id"]: _decidir(rid, ok))
    return True


def reapresentar_pendentes() -> int:
    """Pede de novo aprovação dos pendentes (os botões antigos perdem-se ao reiniciar)."""
    with _lock:
        pend = [dict(x) for x in _itens if x["estado"] == "pendente"]
    for r in pend:
        pedir_aprovacao(r)
    return len(pend)


def vista_lista() -> list:
    with _lock:
        return [dict(x) for x in _itens]


# ---- Ferramentas do Gemini ----
def rascunhar_email(destinatario: str, assunto: str, corpo: str) -> str:
    """Escreve um RASCUNHO de e-mail para o utilizador aprovar. Nunca envia nada.
    Depois de chamares, diz que o rascunho foi para aprovação no Telegram, nunca que foi enviado.

    Args:
        destinatario: um único endereço de e-mail.
        assunto: assunto curto.
        corpo: texto completo do e-mail, em português de Portugal, pronto a enviar.

    Returns:
        Confirmação com o número do rascunho, ou o erro.
    """
    global _prox
    para = _limpa(destinatario, 200)
    if not _EMAIL.match(para):
        return "Erro: destinatário inválido. Preciso de um único endereço de e-mail."
    assunto = _limpa(assunto, 200)
    corpo = str(corpo or "").strip()[:5000]
    if not assunto or not corpo:
        return "Erro: faltam o assunto ou o corpo."
    with _lock:
        r = {"id": _prox, "para": para, "assunto": assunto, "corpo": corpo, "estado": "pendente",
             "criado": datetime.now().isoformat(timespec="seconds")}
        _prox += 1
        _itens.append(r)
        del _itens[:-100]
        _guardar()
    if pedir_aprovacao(r):
        return f"Rascunho #{r['id']} criado e enviado para aprovação no Telegram. Nada foi enviado."
    print("\n" + preview(r))
    return (f"Rascunho #{r['id']} guardado (Telegram desligado, mostrei-o na consola). Nada foi enviado.")


def listar_rascunhos() -> str:
    """Lista os rascunhos de e-mail e o estado de cada um."""
    v = vista_lista()
    if not v:
        return "Não há rascunhos."
    return "\n".join(f"#{x['id']} [{x['estado']}] para {x['para']}: {x['assunto']}" for x in v[-15:])
