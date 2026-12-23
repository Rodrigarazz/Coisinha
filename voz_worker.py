"""Processo que fala UMA frase (lançado por voz.py; matá-lo corta o áudio já).

Uso:  python voz_worker.py edge|sapi   (texto por stdin, UTF-8)
      python voz_worker.py --listar    (mostra as vozes SAPI instaladas)
Códigos de saída: 0 falou; 2 motor indisponível (falta pacote/voz); 3 só Windows; 4 sem rede.
"""
import asyncio
import os
import sys
import tempfile

VOZ_EDGE = os.getenv("COISINHA_VOZ_NOME", "pt-PT-DuarteNeural")  # alternativa: pt-PT-RaquelNeural


def tocar_mp3(caminho: str) -> bool:
    """Toca um mp3 no Windows sem dependências (MCI). Matar o processo pára o som."""
    try:
        import ctypes
        mci = ctypes.windll.winmm.mciSendStringW
    except (ImportError, AttributeError, OSError):
        return False
    mci(f'open "{caminho}" type mpegvideo alias coisinha', None, 0, 0)
    try:
        mci("play coisinha wait", None, 0, 0)
    finally:
        mci("close coisinha", None, 0, 0)
    return True


def falar_edge(texto: str) -> int:
    try:
        import edge_tts
    except ImportError:
        return 2
    fd, caminho = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        try:
            asyncio.run(edge_tts.Communicate(texto, VOZ_EDGE).save(caminho))
        except Exception:
            return 4
        return 0 if tocar_mp3(caminho) else 3
    finally:
        try:
            os.remove(caminho)
        except OSError:
            pass


def escolher_voz_sapi(vozes):
    """Devolve a melhor voz portuguesa (pt-PT primeiro), ou None se não houver nenhuma."""
    def info(v):
        return f"{getattr(v, 'id', '')} {getattr(v, 'name', '')} {getattr(v, 'languages', '')}".lower()
    for teste in (lambda s: "pt-pt" in s or "helena" in s or "portugal" in s,
                  lambda s: "portug" in s or "pt-br" in s or "pt_" in s):
        for v in vozes:
            if teste(info(v)):
                return v
    return None


def falar_sapi(texto: str) -> int:
    try:
        import pyttsx3
        eng = pyttsx3.init()
    except Exception:
        return 2
    voz = escolher_voz_sapi(eng.getProperty("voices") or [])
    if voz is None:
        print("[Voz] AVISO: não há voz portuguesa instalada no Windows; a voz por defeito vai ler português mal.", file=sys.stderr)
    else:
        eng.setProperty("voice", voz.id)
    eng.setProperty("rate", 175)
    eng.say(texto)
    eng.runAndWait()
    return 0


def main() -> int:
    modo = sys.argv[1] if len(sys.argv) > 1 else "sapi"
    if modo == "--listar":
        import pyttsx3
        for v in pyttsx3.init().getProperty("voices"):
            print(v.id, "|", v.name, "|", getattr(v, "languages", ""))
        return 0
    texto = sys.stdin.buffer.read().decode("utf-8", "replace").strip()
    if not texto:
        return 0
    return falar_edge(texto) if modo == "edge" else falar_sapi(texto)


if __name__ == "__main__":
    sys.exit(main())
