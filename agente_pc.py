"""Agente de captura do PC PRINCIPAL (corre neste PC, não no LattePanda).

Estado: módulo novo (Fase 2). Servidor mínimo (stdlib + mss + pillow) que devolve
UMA captura de ecrã quando o Coisinha a pede. Não há streaming, nem controlo do
rato/teclado, nem gravação em disco.

Segurança:
- exige AGENTE_SEGREDO (>=16 caracteres) no cabeçalho X-Segredo; sem ele não arranca
- recusa a captura se a janela em primeiro plano tiver uma palavra da lista de
  bloqueio no título (AGENTE_BLOQUEIO, separadas por vírgula; há uma lista base)
- escreve na consola cada captura feita ou recusada; escreve "p" + Enter para pausar/retomar
- limite de 1 captura a cada 2 s
- fala HTTP simples: usa-o só na rede local ou, melhor, por Tailscale (cifrado),
  definindo AGENTE_HOST para o IP do Tailscale

Uso:  AGENTE_SEGREDO=...  python agente_pc.py     (porta AGENTE_PORTA, defeito 8770)
"""
import hmac
import io
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BLOQUEIO_BASE = ("banco,bank,password,palavra-passe,palavra passe,senha,keepass,bitwarden,1password,"
                 "lastpass,paypal,multibanco,mbway,iban,cartão,cartao,credit card,login,iniciar sessão")
MAX_LARGURA = 1600
INTERVALO_S = 2.0
_pausa = False
_ultimo = 0.0
_lock = threading.Lock()


def titulo_janela() -> str | None:
    """Título da janela em primeiro plano (Windows). None se não der para saber."""
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.GetForegroundWindow()
        n = u.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        return buf.value
    except (ImportError, AttributeError, OSError):
        return None


def capturar_jpeg(monitor: int = 1) -> bytes:
    from mss import MSS
    from PIL import Image
    with MSS() as sct:
        m = sct.monitors[monitor if 0 < monitor < len(sct.monitors) else 1]
        s = sct.grab(m)
        img = Image.frombytes("RGB", s.size, s.bgra, "raw", "BGRX")
    img.thumbnail((MAX_LARGURA, MAX_LARGURA))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=80)
    return out.getvalue()


def palavras_bloqueio() -> list[str]:
    extra = os.getenv("AGENTE_BLOQUEIO", "")
    return [p.strip().lower() for p in (BLOQUEIO_BASE + "," + extra).split(",") if p.strip()]


def bloqueada(titulo: str | None) -> str | None:
    """Devolve a palavra que bloqueia, ou None se pode capturar."""
    if titulo is None:
        return None if os.getenv("AGENTE_PERMITIR_SEM_TITULO") == "1" else "(não consegui ler o título da janela)"
    t = titulo.lower()
    return next((p for p in palavras_bloqueio() if p in t), None)


class _H(BaseHTTPRequestHandler):
    segredo = ""

    def log_message(self, *a):
        pass

    def _resp(self, code, corpo=b"", tipo="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        global _ultimo
        try:
            if not hmac.compare_digest(self.headers.get("X-Segredo", ""), self.segredo):
                print("[Agente] pedido recusado: segredo inválido")
                return self._resp(401, b"nao autorizado")
            p, _, q = self.path.partition("?")
            if p == "/ping":
                return self._resp(200, b"ok")
            if p != "/captura":
                return self._resp(404, b"rota desconhecida")
            if _pausa:
                print("[Agente] captura recusada: em pausa")
                return self._resp(423, "em pausa".encode())
            with _lock:
                agora = time.monotonic()
                if agora - _ultimo < INTERVALO_S:
                    return self._resp(429, b"demasiado depressa")
                _ultimo = agora
            titulo = titulo_janela()
            motivo = bloqueada(titulo)
            if motivo:
                print(f"[Agente] captura recusada: janela sensível ({motivo})")
                return self._resp(403, f"janela sensível: {motivo}".encode())
            mon = int(q.split("monitor=")[1].split("&")[0]) if "monitor=" in q and q.split("monitor=")[1].split("&")[0].isdigit() else 1
            jpg = capturar_jpeg(mon)
            print(f"[Agente] captura enviada ({len(jpg) // 1024} KB)")
            self._resp(200, jpg, "image/jpeg")
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print(f"[Agente] erro: {type(e).__name__}")
            try:
                self._resp(500, b"erro")
            except OSError:
                pass


def _teclado():
    global _pausa
    for linha in sys.stdin:
        if linha.strip().lower() == "p":
            _pausa = not _pausa
            print(f"[Agente] {'EM PAUSA (não captura)' if _pausa else 'ativo'}")


def servir(host: str, porta: int, segredo: str) -> ThreadingHTTPServer:
    _H.segredo = segredo
    return ThreadingHTTPServer((host, porta), _H)


if __name__ == "__main__":
    segredo = os.getenv("AGENTE_SEGREDO", "")
    if len(segredo) < 16:
        sys.exit("Define AGENTE_SEGREDO com pelo menos 16 caracteres (ex.: gera com: python -c \"import secrets;print(secrets.token_urlsafe(24))\").")
    host, porta = os.getenv("AGENTE_HOST", "0.0.0.0"), int(os.getenv("AGENTE_PORTA", "8770"))
    srv = servir(host, porta, segredo)
    threading.Thread(target=_teclado, daemon=True).start()
    print(f"[Agente] a ouvir em {host}:{porta}. Escreve p + Enter para pausar/retomar. Ctrl+C para sair.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
