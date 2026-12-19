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
_bloqueio_ate = 0.0   # enquanto uma sequência do modelo corre, o resto não mexe na cara
_seq_id = 0
ROUPAS = ["gorro", "oculos_professor", "oculos_sol"]
AMBIENTES = ["chuva", "neve", "sol", "noite"]
_look = {"roupa": [], "ambiente": ""}
EXPRESSOES = [
    "normal", "ouvir", "pensa", "ver", "foco", "erro", "feito", "dormir", "musica", "alerta",
    "confuso", "falar", "sorriso", "oculos", "orgulho", "bocejo", "pisca", "surpresa",
    "preocupado", "fechado",
]


def set_face(estado: str, segundos: float = 0.0, _forcar: bool = False):
    """Muda a cara. Com 'segundos', volta sozinha a 'normal' passado esse tempo."""
    if time.time() < _bloqueio_ate and not _forcar:
        return
    _estado["estado"] = estado
    _estado["ate"] = time.time() + segundos if segundos else 0.0


def falar(texto: str):
    """Boca a mexer enquanto 'fala' (duração estimada pelo tamanho do texto)."""
    set_face("falar", min(20.0, max(1.2, len(texto) * 0.055)))


def mudar_cara(estados: list[str], segundos_cada: float = 3.0) -> str:
    """Muda a expressão da cara do Rodrigo no ecrã, de verdade (não basta descrever em texto).

    Usa sempre que o utilizador pedir uma expressão ou uma sequência de expressões.

    Args:
        estados: expressões por ordem (máx. 10). Valores aceites: normal, ouvir, pensa, ver,
            foco, erro, feito, dormir, musica, alerta, confuso, falar, sorriso, oculos,
            orgulho, bocejo, pisca, surpresa, preocupado, fechado.
        segundos_cada: duração de cada expressão em segundos (0.5 a 30).

    Returns:
        Texto a confirmar o que vai ser mostrado, ou o erro.
    """
    global _bloqueio_ate, _seq_id
    if isinstance(estados, str):
        estados = [estados]
    estados = [str(e).strip().lower() for e in (estados or [])][:10]
    invalidos = [e for e in estados if e not in EXPRESSOES]
    if not estados or invalidos:
        return f"Erro: expressões inválidas {invalidos}. Válidas: {', '.join(EXPRESSOES)}"
    seg = min(30.0, max(0.5, float(segundos_cada)))
    _seq_id += 1
    meu_id = _seq_id
    _bloqueio_ate = time.time() + len(estados) * seg + 0.5

    def _correr():
        for e in estados:
            if _seq_id != meu_id:
                return
            set_face(e, seg, _forcar=True)
            time.sleep(seg)
        if _seq_id == meu_id:
            set_face("normal", _forcar=True)

    threading.Thread(target=_correr, daemon=True).start()
    return f"A mostrar {', '.join(estados)} ({seg:g}s cada)."


def set_look(roupa: list | None = None, ambiente: str | None = None):
    """Acessórios e ambiente. None = não mexe; [] ou "" = tirar tudo."""
    if roupa is not None:
        _look["roupa"] = [r for r in roupa if r in ROUPAS]
    if ambiente is not None:
        _look["ambiente"] = ambiente if ambiente in AMBIENTES else ""


def vestir(roupa: list[str]) -> str:
    """Põe ou tira acessórios na cara. Só mexe na roupa, nunca no ambiente.
    Usa apenas quando o utilizador pedir acessórios explicitamente. Define a roupa COMPLETA:
    o que não indicares é retirado; roupa=[] tira tudo.

    Args:
        roupa: acessórios pedidos: gorro, oculos_professor, oculos_sol. Podes combinar vários.

    Returns:
        Texto a confirmar a roupa nova, ou o erro.
    """
    if isinstance(roupa, str):
        roupa = [roupa]
    roupa = [str(r).strip().lower() for r in (roupa or [])]
    invalidos = [r for r in roupa if r not in ROUPAS]
    if invalidos:
        return f"Erro: roupa inválida {invalidos}. Válidas: {', '.join(ROUPAS)}."
    set_look(roupa=roupa)
    return f"Roupa: {', '.join(roupa) or 'nenhuma'}."


def mudar_ambiente(ambiente: str) -> str:
    """Muda o ambiente do ecrã (efeito visual por trás/por cima da cara). Só mexe no ambiente,
    nunca na roupa. Usa apenas quando o utilizador pedir esse ambiente explicitamente.

    Args:
        ambiente: chuva, neve, sol ou noite. Vazio ("") tira o ambiente.

    Returns:
        Texto a confirmar o ambiente novo, ou o erro.
    """
    ambiente = (ambiente or "").strip().lower()
    if ambiente and ambiente not in AMBIENTES:
        return f"Erro: ambiente inválido {ambiente!r}. Válidos: {', '.join(AMBIENTES)}."
    set_look(ambiente=ambiente)
    return f"Ambiente: {ambiente or 'nenhum'}."


def _atual() -> dict:
    if _estado["ate"] and time.time() > _estado["ate"]:
        set_face("normal")
    tema = "dia" if 7 <= datetime.now().hour < 19 else "noite"
    return {"estado": _estado["estado"], "tema": tema, **_look}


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
