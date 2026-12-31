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
import temporizadores
import telegram_bot
import avisos
import voz
import visual_local
import tv
import bambu
import emails
import job_pipeline
import pc_remoto
import face_state
from face_state import iniciar, sequencia, set_face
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
    "Para mudar a expressão da cara, acessórios (gorro, óculos) ou ambiente (chuva, neve, sol, noite) "
    "usa SEMPRE a ferramenta sequencia, mesmo para uma só coisa, e nunca descrevas isso só em texto. "
    "Pedidos com fases (depois, a seguir, no fim) = UMA chamada a sequencia com um passo por fase. "
    "Roupa e ambiente são independentes: só os mudes se o utilizador os pedir."
)
_DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
_agora = datetime.now()
instrucoes_tempo = (
    "Para temporizadores ('daqui a X') usa criar_temporizador; para alarmes a uma hora do relógio usa criar_alarme. "
    "Usa listar_temporizadores antes de cancelar. Confirma sempre ao utilizador a hora de fim devolvida pela ferramenta."
)
instrucoes_email = (
    "Para e-mails só podes escrever RASCUNHOS com rascunhar_email; não consegues enviar nada. "
    "Nunca digas que enviaste: diz que o rascunho aguarda aprovação no Telegram. Pede o endereço se não o tiveres."
)
instrucoes_pc = (
    "Para ver o ecrã do PC principal usa ver_pc_principal, só quando o utilizador pedir explicitamente. "
    "Se for recusado por janela sensível ou pausa, explica e não insistas."
)
instrucoes_tv = (
    "Para a televisão usa controlar_tv (ligar, desligar, volume, canal, apps, setas...). "
    "Só mexes na TV quando o utilizador pedir. Diz o que a ferramenta devolveu, sem inventar sucesso."
)
instrucoes_bambu = (
    "Para a impressora 3D (Bambu P1S do utilizador) usa estado_impressora; só lê o estado, nunca inicia nem cancela impressões. "
    "Se a ferramenta disser que não conseguiu ler, repete isso sem inventar."
)
instrucoes_data = (
    f"Data e hora de agora: {_DIAS[_agora.weekday()]}-feira, "
    f"{_agora:%d/%m/%Y %H:%M} (hora de Portugal). Usa-a para calcular idades e prazos."
).replace("sábado-feira", "sábado").replace("domingo-feira", "domingo")
system_instruction = "\n\n".join(
    p for p in (regras_txt, instrucoes_docs, instrucoes_cara, instrucoes_tempo, instrucoes_email, instrucoes_pc, instrucoes_tv, instrucoes_bambu, instrucoes_data) if p
)

config_chat = types.GenerateContentConfig(
    tools=[
        listar_documentos_teste,
        ler_documento_teste,
        ler_todos_documentos_teste,
        sequencia,
        temporizadores.criar_temporizador,
        temporizadores.criar_alarme,
        temporizadores.listar_temporizadores,
        temporizadores.cancelar_temporizador,
        emails.rascunhar_email,
        emails.listar_rascunhos,
        job_pipeline.listar_candidaturas,
        job_pipeline.preparar_email_candidatura,
        pc_remoto.ver_pc_principal,
        tv.controlar_tv,
        bambu.estado_impressora,
    ],
    system_instruction=system_instruction,
    automatic_function_calling=types.AutomaticFunctionCallingConfig(maximum_remote_calls=25),
)

def texto_de(r) -> str:
    """Resposta em texto; se o modelo só fez chamadas e não escreveu nada, devolve um aviso em vez de None."""
    try:
        txt = getattr(r, "text", None)
    except Exception:
        txt = None
    if not txt:
        try:
            partes = r.candidates[0].content.parts or []
            txt = "".join(p.text for p in partes if getattr(p, "text", None))
        except Exception:
            txt = ""
    return (txt or "").strip() or "Feito (não tive mais nada a dizer)."


chat = client.chats.create(model="gemini-3.5-flash-lite", config=config_chat)

face_state.hook_log = lambda msg: gravar_log_async(f"[Ferramenta] {msg}")

def enviar_ao_gemini(*args, **kwargs):
    """chat.send_message com 3 tentativas quando o Gemini está sobrecarregado (503/500)."""
    esperas = (2, 5, 10)
    for i in range(len(esperas) + 1):
        try:
            return chat.send_message(*args, **kwargs)
        except Exception as e:
            s = str(e)
            transitorio = any(k in s for k in ("503", "UNAVAILABLE", "500 INTERNAL"))
            if not transitorio or i == len(esperas):
                raise
            print(f"[Coisinha] Gemini ocupado, tento outra vez em {esperas[i]}s...")
            time.sleep(esperas[i])


lock_chat = threading.Lock()  # a consola, o F8 e o Telegram partilham a mesma conversa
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
            with lock_chat:
                resp_ecra = enviar_ao_gemini(
                    f"[Contexto visual ({foco})]: {resumo}\n"
                    "Responde de forma curta se houver algo pendente; senão confirma em 1 linha."
                )
            print(f"\n[Coisinha] {texto_de(resp_ecra)}")
            voz.dizer(texto_de(resp_ecra))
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
keyboard.add_hotkey("f10", voz.parar)  # corta a fala já

def _aviso_tempo(ev: dict):
    txt = f"{'(atrasado) ' if ev['atrasado'] else ''}Acabou: {ev['rotulo']}!"
    print(f"\n[Coisinha] {txt}")
    set_face("alerta", 15)
    avisos.apitar(4)
    avisos.popup(txt, "Coisinha ⏰")
    voz.dizer(txt)
    gravar_log_async(f"[Temporizador] {txt}")
    telegram_bot.enviar(f"⏰ {txt}")


def _tg_texto(texto: str) -> str:
    local = (visual_local.tentar(texto) or tv.tentar(texto))
    if local:
        gravar_log_async(f"[Telegram] Tu: {texto} | Coisinha(local): {local}")
        return local
    set_face("pensa", 30)
    try:
        with lock_chat:
            r = enviar_ao_gemini(texto)
    finally:
        if face_state._estado["estado"] == "pensa":
            set_face("normal")
    gravar_log_async(f"[Telegram] Tu: {texto} | Coisinha: {texto_de(r)}")
    return texto_de(r)


def _tg_estado() -> str:
    return f"Cara: {face_state._atual()['estado']}\n{temporizadores.listar_temporizadores()}"


telegram_bot.on_texto = _tg_texto
telegram_bot.estado = _tg_estado


temporizadores.callback = _aviso_tempo
temporizadores.iniciar()
emails.carregar()
telegram_bot.iniciar()
iniciar()
print("Coisinha pronta. Usa F8 (ecrã), F10 (calar) ou: /ecra [seg] [foco] | /sair")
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

        local = (visual_local.tentar(msg) or tv.tentar(msg))
        if local:
            print(f"Coisinha: {local}")
            voz.dizer(local)
            gravar_log_async(f"Tu: {msg} | Coisinha(local): {local}")
            continue

        set_face("pensa")
        try:
            with lock_chat:
                resposta = enviar_ao_gemini(msg)
        except Exception as e:
            set_face("erro", 4)
            print(f"[Coisinha] Erro: {e}")
            continue

        print(f"Coisinha: {texto_de(resposta)}")
        voz.dizer(texto_de(resposta))
        gravar_log_async(f"Tu: {msg} | Coisinha: {texto_de(resposta)}")
finally:
    try:
        registar_na_drive("Sessão encerrada.")
    except Exception as e:
        print(f"\n[Drive aviso] Falhou ao gravar encerramento: {e}")