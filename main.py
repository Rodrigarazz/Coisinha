import os
from datetime import datetime
from pathlib import Path
import queue
import threading
import time
import keyboard
from dotenv import load_dotenv
from google import genai
from google.genai import types
from docs_tools import (
    ler_documento_teste,
    ler_todos_documentos_teste,
    listar_documentos_teste,
)
from drive_sync import registar_na_drive
import face_state
from face_state import falar, iniciar, mudar_ambiente, mudar_cara, sequencia, set_face, vestir
from ver_ecra import ver_ecra

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

regras_path = Path(__file__).resolve().parent / "regras.md"
try:
    regras_txt = regras_path.read_text(encoding="utf-8-sig").strip()
except OSError as e:
    regras_txt = ""
    print(f"[Aviso] Não foi possível ler regras.md: {e}")

instrucoes_docs = (
    "Quando o utilizador pedir para procurar ou comparar documentos locais, "
    "usa sempre as ferramentas docs_tools em vez de inventar. "
    "Indica o nome exato do ficheiro e cita o trecho relevante."
)
instrucoes_cara = (
    "Para mudares de expressão usa a ferramenta mudar_cara. "
    "Nunca descrevas expressões entre parênteses ou asteriscos: ou chamas a ferramenta ou não dizes nada. "
    "Acessórios (gorro, óculos) e ambiente (chuva, neve, sol, noite) são coisas independentes: "
    "usa vestir só para acessórios e mudar_ambiente só para o ambiente, e só quando o utilizador os pedir. "
    "Se o pedido tiver várias fases no tempo (depois, a seguir, no fim), usa SÓ a ferramenta sequencia, "
    "com um passo por fase, e não as outras três."
)
_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_agora = datetime.now()
instrucoes_data = (
    f"Data e hora de agora: {_DIAS[_agora.weekday()]}-feira, "
    f"{_agora:%d/%m/%Y %H:%M} (hora de Portugal). Usa-a para calcular idades e prazos."
).replace("sábado-feira", "sábado").replace("domingo-feira", "domingo")
system_instruction = "\n\n".join(
    p for p in (regras_txt, instrucoes_docs, instrucoes_cara, instrucoes_data) if p
)

config_chat = types.GenerateContentConfig(
    tools=[
        listar_documentos_teste,
        ler_documento_teste,
        ler_todos_documentos_teste,
        mudar_cara,
        vestir,
        mudar_ambiente,
        sequencia,
    ],
    system_instruction=system_instruction,
)

chat = client.chats.create(model="gemini-3.5-flash-lite", config=config_chat)

face_state.hook_log = lambda msg: gravar_log_async(f"[Ferramenta] {msg}")

pedidos_ecra = queue.Queue()
lock_ecra = threading.Lock()
ultimo_f8 = 0.0
COOLDOWN_S = 3.0


def gravar_log_async(linha: str):
    def _job():
        try:
            registar_na_drive(linha)
        except Exception as e:
            print(f"\n[Drive aviso] Falhou a gravação: {e}")

    threading.Thread(target=_job, daemon=True).start()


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
        set_face("ver")
        resumo = ver_ecra(foco=foco, atraso_s=atraso_s)
        if resumo:
            gravar_log_async(f"[ECRÃ | {foco}] {resumo}")
            set_face("pensa")
            resp_ecra = chat.send_message(
                f"[Contexto visual ({foco})]: {resumo}\n"
                "Responde de forma curta se houver algo pendente; senão confirma em 1 linha."
            )
            print(f"\n[Coisinha] {resp_ecra.text}")
            falar(resp_ecra.text)
        else:
            set_face("normal")
    except Exception:
        set_face("erro", 4)
        raise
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

iniciar()
print("Coisinha pronta. Usa F8 ou: /ecra [seg] [foco] | /sair")
gravar_log_async("Sessão iniciada.")

try:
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

        set_face("pensa")
        try:
            resposta = chat.send_message(msg)
        except Exception as e:
            set_face("erro", 4)
            print(f"[Coisinha] Erro: {e}")
            continue

        print(f"Coisinha: {resposta.text}")
        falar(resposta.text)
        gravar_log_async(f"Tu: {msg} | Coisinha: {resposta.text}")
finally:
    try:
        registar_na_drive("Sessão encerrada.")
    except Exception as e:
        print(f"\n[Drive aviso] Falhou ao gravar encerramento: {e}")