"""Estado da cara da Coisinha. Uso: iniciar(); set_face("pensa"); falar(texto)."""
import json
import threading
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).parent / "cara"
PORTA = 8765
_estado = {"estado": "normal", "ate": 0.0}


def set_face(estado: str, segundos: float = 0.0):
    """Muda a cara. Com 'segundos', volta sozinha a 'normal' passado esse tempo."""
    _estado["estado"] = estado
    _estado["ate"] = time.time() + segundos if segundos else 0.0


def falar(texto: str):
    """Boca a mexer enquanto 'fala' (duração estimada pelo tamanho do texto)."""
    set_face("falar", min(20.0, max(1.2, len(texto) * 0.055)))


def _atual() -> dict:
    if _estado["ate"] and time.time() > _estado["ate"]:
        set_face("normal")
    tema = "dia" if 7 <= datetime.now().hour < 19 else "noite"
    return {"estado": _estado["estado"], "tema": tema}


class _H(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.split("?")[0] == "/estado":
            corpo = json.dumps(_atual()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(corpo)
        else:
            try:
                super().do_GET()
            except (BrokenPipeError, ConnectionResetError):
                pass

    def log_message(self, *a):
        pass


def iniciar():
    """Serve a cara em http://127.0.0.1:8765 (só neste PC)."""
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORTA), partial(_H, directory=str(RAIZ)))
    except OSError as e:
        print(f"[Cara aviso] Não consegui abrir a porta {PORTA}: {e}")
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[Cara] abre http://127.0.0.1:{PORTA}  (tecla D = botões de teste)")
