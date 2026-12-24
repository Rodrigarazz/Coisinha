"""Bot do Telegram (Fase 1). Só stdlib (urllib), sem dependências novas.

Estado: módulo novo. Lê TELEGRAM_TOKEN e TELEGRAM_ALLOWED_ID do .env; sem eles
fica desligado. Só obedece ao ID autorizado, em chat privado; tudo o resto é
ignorado em silêncio. O token nunca é impresso nem registado.

API para o resto do Coisinha:
  enviar(texto)                              -> mensagem ao dono
  pedir_aprovacao(texto, ao_decidir)         -> botões Aprovar/Recusar; ao_decidir(bool)
Callbacks que o main.py define:
  on_texto(texto) -> str    conversa livre com o Gemini
  estado() -> str           resumo para /estado
"""
import json
import os
import secrets
import threading
import time
import ssl
import urllib.error
import urllib.request

try:  # lista de certificados do certifi: o Python do Windows falhava com a do sistema
    import certifi
    _CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _CTX = ssl.create_default_context()

BASE = "https://api.telegram.org"
APROVACAO_TTL_S = 600
_token = ""
_dono = 0
_pendentes: dict[str, tuple[float, object]] = {}
_lock = threading.Lock()
on_texto = None
estado = None
ativo = False


def _api(metodo: str, dados: dict | None = None, timeout: int = 40) -> dict:
    req = urllib.request.Request(
        f"{BASE}/bot{_token}/{metodo}",
        data=json.dumps(dados or {}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Telegram {metodo}: HTTP {e.code}") from None  # sem URL (tem o token)
    except urllib.error.URLError as e:
        # e.reason traz a causa (DNS, SSL, ligação recusada) e nunca o URL
        raise RuntimeError(f"Telegram {metodo}: sem ligação ({e.reason})") from None
    except (OSError, ValueError) as e:
        raise RuntimeError(f"Telegram {metodo}: {type(e).__name__}") from None


def enviar(texto: str, teclado: list | None = None) -> bool:
    if not ativo:
        return False
    dados = {"chat_id": _dono, "text": texto[:4000]}
    if teclado:
        dados["reply_markup"] = {"inline_keyboard": teclado}
    try:
        _api("sendMessage", dados, timeout=15)
        return True
    except RuntimeError as e:
        print(f"[Telegram aviso] {e}")
        return False


def pedir_aprovacao(texto: str, ao_decidir) -> str:
    """Mostra o preview com Aprovar/Recusar. Nada acontece sem toque explícito."""
    pid = secrets.token_hex(4)
    with _lock:
        _pendentes[pid] = (time.time() + APROVACAO_TTL_S, ao_decidir)
    enviar(texto, [[{"text": "✅ Aprovar", "callback_data": f"ok:{pid}"},
                    {"text": "❌ Recusar", "callback_data": f"no:{pid}"}]])
    return pid


def _decidir(cb: dict):
    quem = cb.get("from", {}).get("id")
    if quem != _dono:
        return
    acao, _, pid = (cb.get("data") or "").partition(":")
    with _lock:
        item = _pendentes.pop(pid, None)
    try:
        _api("answerCallbackQuery", {"callback_query_id": cb["id"]}, timeout=10)
    except RuntimeError:
        pass
    if not item or item[0] < time.time():
        enviar("Esse pedido já expirou ou já foi decidido.")
        return
    aprovado = acao == "ok"
    try:
        item[1](aprovado)
    except Exception as e:
        enviar(f"Erro ao executar: {type(e).__name__}")
        return
    enviar("Aprovado." if aprovado else "Recusado.")


AJUDA = ("Comandos:\n/estado – como está o Coisinha\n/temporizadores – o que está ativo\n"
         "/rascunhos – rascunhos de e-mail por aprovar\n/ajuda – esta lista\nQualquer outro texto vai para o Coisinha.")


def _mensagem(m: dict):
    if m.get("from", {}).get("id") != _dono or m.get("chat", {}).get("id") != _dono:
        # só o dono, em privado. Regista o ID (não é segredo) para ajudar a configurar
        print(f"[Telegram] mensagem ignorada do ID {m.get('from', {}).get('id')}; o autorizado é {_dono}")
        return
    t = (m.get("text") or "").strip()
    if not t:
        return
    cmd = t.split()[0].split("@")[0].lower()
    if cmd in ("/start", "/ajuda"):
        enviar(AJUDA)
    elif cmd == "/estado":
        enviar(estado() if estado else "Sem estado disponível.")
    elif cmd == "/temporizadores":
        import temporizadores
        enviar(temporizadores.listar_temporizadores())
    elif cmd == "/rascunhos":
        import emails
        n = emails.reapresentar_pendentes()
        if not n:
            enviar("Não há rascunhos pendentes.")
    elif t.startswith("/"):
        enviar("Comando desconhecido. /ajuda")
    elif on_texto:
        try:
            enviar(on_texto(t) or "(sem resposta)")
        except Exception as e:
            nome = type(e).__name__
            dica = " (o Gemini deu erro do lado dele, costuma passar: tenta outra vez)" if nome in ("ServerError", "APIError", "ClientError") else ""
            print(f"[Telegram aviso] erro ao tratar mensagem: {nome}: {e}")
            enviar(f"Erro: {nome}{dica}")


def _processar(u: dict):
    if "callback_query" in u:
        _decidir(u["callback_query"])
    elif "message" in u:
        _mensagem(u["message"])


def _loop():
    offset, falhas = 0, 0
    try:
        print(f"[Telegram] token do bot @{_api('getMe', timeout=15)['result']['username']}")
    except (RuntimeError, KeyError) as e:
        print(f"[Telegram aviso] getMe falhou: {e}")
    while True:
        try:
            r = _api("getUpdates", {"offset": offset, "timeout": 25, "allowed_updates": ["message", "callback_query"]}, timeout=40)
            falhas = 0
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                try:
                    _processar(u)
                except Exception as e:
                    print(f"[Telegram aviso] {type(e).__name__}")
        except RuntimeError as e:
            falhas += 1
            if falhas in (1, 10):
                print(f"[Telegram aviso] {e} (a tentar de novo)")
            time.sleep(min(60, 2 ** min(falhas, 6)))


def iniciar() -> bool:
    global _token, _dono, ativo
    _token = os.getenv("TELEGRAM_TOKEN", "").strip()
    try:
        _dono = int(os.getenv("TELEGRAM_ALLOWED_ID", "").strip())
    except ValueError:
        _dono = 0
    if not _token or not _dono:
        print("[Telegram] desligado (falta TELEGRAM_TOKEN ou TELEGRAM_ALLOWED_ID no .env)")
        return False
    ativo = True
    threading.Thread(target=_loop, daemon=True).start()
    print("[Telegram] ligado")
    return True
