"""Voz do Coisinha (Fase 2): fala em voz alta; cada frase corre num processo à parte.

Estado: módulo novo, reescrito após testes no LattePanda (a voz SAPI soava robótica e,
depois de interromper com F10, o pyttsx3 não voltava a falar). Agora:
- motor principal: voz neuronal pt-PT do Edge (pacote edge-tts, grátis, precisa de rede)
- reserva: voz SAPI do Windows (pyttsx3), offline
- sem nenhum dos dois: boca animada com duração estimada (comportamento antigo)
- parar() mata o processo que fala: corte imediato, sem estados presos
COISINHA_VOZ=0 desliga; COISINHA_VOZ_MOTOR=edge|sapi força um motor.
Pendente (stub): ouvir (microfone).
"""
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

import face_state

MAX_CHARS = 600
WORKER = Path(os.getenv("COISINHA_VOZ_WORKER", str(Path(__file__).parent / "voz_worker.py")))
_lock = threading.Lock()  # uma frase de cada vez
_proc: subprocess.Popen | None = None
_interrompido = False
_avisos: set[str] = set()


def limpar(texto: str) -> str:
    """Tira o que não se deve ler em voz alta (markdown, links, código)."""
    t = re.sub(r"```.*?```", " ", str(texto), flags=re.S)
    t = re.sub(r"https?://\S+", " ligação ", t)
    t = re.sub(r"[*_`#>|~]+", "", t)
    return re.sub(r"\s+", " ", t).strip()[:MAX_CHARS]


def _avisar(msg: str):
    if msg not in _avisos:
        _avisos.add(msg)
        print(f"[Voz aviso] {msg}")


def _motores() -> list[str]:
    forcado = os.getenv("COISINHA_VOZ_MOTOR", "").strip().lower()
    return [forcado] if forcado in ("edge", "sapi") else ["edge", "sapi"]


def _correr(motor: str, texto: str) -> int:
    """Lança o worker, espera, devolve o código de saída (-1 se foi interrompido)."""
    global _proc
    p = subprocess.Popen([sys.executable, str(WORKER), motor], stdin=subprocess.PIPE,
                         stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _proc = p
    try:
        _, err = p.communicate(texto.encode("utf-8"))
    finally:
        _proc = None
    if err:
        _avisar(err.decode("utf-8", "replace").strip().splitlines()[-1][:200])
    return -1 if _interrompido else p.returncode


def _dizer(texto: str):
    global _interrompido
    with _lock:
        _interrompido = False
        face_state.set_face("falar", 90)  # boca a mexer até acabar o áudio
        codigo = 2
        for motor in _motores():
            codigo = _correr(motor, texto)
            if codigo in (0, -1):
                break
            _avisar(f"motor '{motor}' falhou (código {codigo}){': sem rede?' if codigo == 4 else ''}")
        if codigo not in (0, -1):  # nenhum motor falou
            _avisar("sem voz disponível: instala edge-tts ou pyttsx3 (uso só a boca animada)")
            face_state.falar(texto)
            return
        face_state.set_face("normal")


def dizer(texto: str):
    """Fala `texto` sem bloquear. Com a voz desligada, só anima a boca."""
    t = limpar(texto)
    if not t:
        return
    if os.getenv("COISINHA_VOZ", "1").strip() == "0":
        face_state.falar(t)
        return
    threading.Thread(target=_dizer, args=(t,), daemon=True).start()


def parar():
    """Corta a fala já (F10): mata o processo que está a falar."""
    global _interrompido
    _interrompido = True
    p = _proc
    if p and p.poll() is None:
        try:
            p.kill()
        except OSError:
            pass
