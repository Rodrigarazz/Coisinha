import os
import queue
import threading
import time
import keyboard
from dotenv import load_dotenv
from google import genai
from ver_ecra import ver_ecra

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
chat = client.chats.create(model="gemini-3.5-flash-lite")

pedidos_ecra = queue.Queue()
lock_ecra = threading.Lock()
ultimo_f8 = 0.0
COOLDOWN_S = 3.0


def on_f8():
    global ultimo_f8
    agora = time.monotonic()
    if agora - ultimo_f8 < COOLDOWN_S:
        return
    ultimo_f8 = agora
    pedidos_ecra.put((0, "a pergunta ou erro principal visível"))


def processar_ecra(atraso_s: int, foco: str):
    if not lock_ecra.acquire(blocking=False):
        print("\n[Coisinha] Já estou a analisar um ecrã, aguarda.")
        return
    try:
        resumo = ver_ecra(foco=foco, atraso_s=atraso_s)
        if resumo:
            chat.send_message(
                f"[Contexto visual ({foco})]: {resumo}\n"
                "Responde de forma curta se houver algo pendente; senão confirma em 1 linha."
            )
    finally:
        lock_ecra.release()


def worker_ecra():
    while True:
        atraso_s, foco = pedidos_ecra.get()
        try:
            processar_ecra(atraso_s, foco)
        finally:
            pedidos_ecra.task_done()


threading.Thread(target=worker_ecra, daemon=True).start()
keyboard.add_hotkey("f8", on_f8)

print("Coisinha pronta. Usa F8 ou: /ecra [seg] [foco] | /sair")

while True:
    msg = input("\nTu: ").strip()
    if not msg:
        continue
    if msg.lower() in ("/sair", "sair"):
        break
    if msg.startswith("/ecra"):
        partes = msg[5:].strip().split()
        atraso = int(partes.pop(0)) if partes and partes[0].isdigit() else 0
        foco = " ".join(partes).strip() or "a pergunta ou erro principal visível"
        processar_ecra(atraso, foco)
        continue

    resposta = chat.send_message(msg)
    print(f"Coisinha: {resposta.text}")