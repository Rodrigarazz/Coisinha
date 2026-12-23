"""Avisos no PC: apito e pop-up (sem ficheiros nem dependências).

Estado: módulo novo. Windows: winsound para o apito e MessageBoxW (sempre por
cima) para o pop-up. Outros sistemas: sinal do terminal e só texto. Tudo corre
em threads próprias para nunca bloquear o Coisinha. TTS (voz) fica para a Fase 2.
"""
import sys
import threading
import time

_popup_lock = threading.Lock()


def _tocar(padrao):
    try:
        import winsound
        for freq, ms in padrao:
            winsound.Beep(freq, ms)
            time.sleep(0.08)
    except ImportError:  # não é Windows
        for _ in padrao:
            sys.stdout.write("\a")
            sys.stdout.flush()
            time.sleep(0.3)
    except Exception as e:  # sem placa de som, sem permissões...
        print(f"[Aviso som] {type(e).__name__}")


def apitar(vezes: int = 3, freq: int = 880, ms: int = 300):
    """Toca `vezes` apitos sem bloquear."""
    padrao = [(freq, ms)] * max(1, min(int(vezes), 10))
    threading.Thread(target=_tocar, args=(padrao,), daemon=True).start()


def _caixa(titulo: str, texto: str):
    with _popup_lock:  # um pop-up de cada vez, os outros esperam na fila
        try:
            import ctypes
            # 0x40 ícone info | 0x1000 modal ao sistema | 0x40000 sempre por cima
            ctypes.windll.user32.MessageBoxW(0, texto, titulo, 0x40 | 0x1000 | 0x40000)
        except (ImportError, AttributeError, OSError):
            pass  # sem janelas (Linux/headless): o texto já foi para a consola


def popup(texto: str, titulo: str = "Coisinha"):
    """Mostra uma janela sempre por cima, sem bloquear."""
    threading.Thread(target=_caixa, args=(titulo, str(texto)[:500]), daemon=True).start()
