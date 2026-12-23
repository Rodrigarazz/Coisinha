"""Voz do Coisinha (Fase 2): fala em voz alta, offline, com a voz portuguesa do Windows.

Estado: módulo novo. Usa pyttsx3 (SAPI5 no Windows). A boca mexe enquanto o áudio
toca (e não por estimativa). parar() corta a fala de imediato (F10 no main.py).
Sem pyttsx3, sem voz portuguesa ou com COISINHA_VOZ=0 cai para a boca com tempo
estimado (comportamento anterior). Pendente (stub): ouvir (microfone) e vozes
neuronais online.
"""
import os
import re
import threading

import face_state

MAX_CHARS = 600
_parar_ev = threading.Event()
_lock = threading.Lock()  # uma frase de cada vez
_avisou = False


def limpar(texto: str) -> str:
    """Tira o que não se deve ler em voz alta (markdown, links, código)."""
    t = re.sub(r"```.*?```", " ", str(texto), flags=re.S)
    t = re.sub(r"https?://\S+", " ligação ", t)
    t = re.sub(r"[*_`#>|~]+", "", t)
    return re.sub(r"\s+", " ", t).strip()[:MAX_CHARS]


def _escolher_voz(eng):
    """Prefere português de Portugal; aceita qualquer português; senão fica a voz por defeito."""
    try:
        vozes = eng.getProperty("voices") or []
    except Exception:
        return
    def info(v):
        return f"{getattr(v, 'id', '')} {getattr(v, 'name', '')} {getattr(v, 'languages', '')}".lower()
    for teste in (lambda s: "pt-pt" in s or "helena" in s or "portugal" in s,
                  lambda s: "portug" in s or "pt-br" in s or "pt_" in s):
        for v in vozes:
            if teste(info(v)):
                eng.setProperty("voice", v.id)
                return


def _avisar(msg: str):
    global _avisou
    if not _avisou:
        _avisou = True
        print(f"[Voz aviso] {msg} (uso só a boca animada)")


def _dizer(texto: str):
    with _lock:
        _parar_ev.clear()
        try:
            import pyttsx3
        except ImportError:
            _avisar("falta pyttsx3: pip install pyttsx3")
            face_state.falar(texto)
            return
        try:
            eng = pyttsx3.init()
            _escolher_voz(eng)
            eng.setProperty("rate", 175)
            eng.connect("started-word", lambda name, location, length: eng.stop() if _parar_ev.is_set() else None)
            face_state.set_face("falar", 90)  # a boca mexe até acabar o áudio
            eng.say(texto)
            eng.runAndWait()
        except Exception as e:  # sem placa de som, sem voz instalada...
            _avisar(f"voz indisponível ({type(e).__name__})")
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
    """Corta a fala já (F10). Seguro de chamar a qualquer altura."""
    _parar_ev.set()
