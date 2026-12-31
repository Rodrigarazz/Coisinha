"""Bambu Lab P1S (so leitura): estado da impressora por MQTT em modo LAN.

Nunca inicia, pausa nem cancela impressoes. So le o estado.
.env: BAMBU_IP, BAMBU_SERIAL, BAMBU_ACCESS_CODE (nunca no codigo, nunca no GitHub).
"""
import json
import os
import ssl
import threading
import time

try:
    import paho.mqtt.client as mqtt
except ImportError:          # o resto do Coisinha continua a funcionar sem isto
    mqtt = None

_estado = {}
_ts = 0.0
_ligado = False
_erro = ""
_lock = threading.Lock()
_cliente = None
_arrancou = False


def _cfg():
    return (os.getenv("BAMBU_IP", "").strip(), os.getenv("BAMBU_SERIAL", "").strip(),
            os.getenv("BAMBU_ACCESS_CODE", "").strip())


def configurado() -> bool:
    return all(_cfg()) and mqtt is not None


def _on_connect(c, _u, _f, rc, *_a):
    global _ligado, _erro
    ip, serie, _ = _cfg()
    if rc == 0:
        _ligado, _erro = True, ""
        c.subscribe(f"device/{serie}/report")
        c.publish(f"device/{serie}/request", json.dumps({"pushing": {"sequence_id": "1", "command": "pushall"}}))
    else:
        _ligado, _erro = False, f"MQTT recusou a ligacao (codigo {rc}); confirma o access code"


def _on_disconnect(*_a):
    global _ligado
    _ligado = False


def _on_message(_c, _u, msg):
    global _ts
    try:
        dados = json.loads(msg.payload.decode("utf-8", "ignore")).get("print")
    except Exception:
        return
    if isinstance(dados, dict):
        with _lock:
            _estado.update(dados)
            _ts = time.time()


def _arrancar():
    global _cliente, _arrancou, _erro
    if _arrancou or not configurado():
        return
    _arrancou = True
    ip, _serie, codigo = _cfg()
    try:
        try:
            c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=f"coisinha-{os.getpid()}")
        except AttributeError:
            c = mqtt.Client(client_id=f"coisinha-{os.getpid()}")
        c.username_pw_set("bblp", codigo)
        c.tls_set(cert_reqs=ssl.CERT_NONE)      # a impressora usa certificado proprio
        c.tls_insecure_set(True)
        c.on_connect, c.on_disconnect, c.on_message = _on_connect, _on_disconnect, _on_message
        c.reconnect_delay_set(2, 30)
        c.connect_async(ip, 8883, 30)
        c.loop_start()
        _cliente = c
    except Exception as e:
        _erro = f"{type(e).__name__}: {e}"
        _arrancou = False


def _pedir_atualizacao():
    if _cliente is not None and _ligado:
        try:
            _cliente.publish(f"device/{_cfg()[1]}/request",
                             json.dumps({"pushing": {"sequence_id": "2", "command": "pushall"}}))
        except Exception:
            pass


_ESTADOS = {"IDLE": "parada", "RUNNING": "a imprimir", "PAUSE": "em pausa", "FINISH": "terminou",
            "FAILED": "falhou", "PREPARE": "a preparar", "SLICING": "a preparar"}


def dados() -> dict:
    """Dicionario simples para o HUD. Nunca levanta excecoes."""
    if mqtt is None:
        return {"ok": False, "motivo": "falta instalar paho-mqtt (pip install -r requirements.txt)"}
    if not configurado():
        return {"ok": False, "motivo": "faltam BAMBU_IP, BAMBU_SERIAL e BAMBU_ACCESS_CODE no .env"}
    _arrancar()
    _pedir_atualizacao()
    with _lock:
        e = dict(_estado)
        idade = time.time() - _ts if _ts else None
    if not e:
        return {"ok": False, "motivo": _erro or "a ligar a impressora..." if not _ligado else "a ligar... (ainda sem dados)"}
    gs = str(e.get("gcode_state", "")).upper()
    return {
        "ok": True,
        "estado": _ESTADOS.get(gs, gs.lower() or "desconhecido"),
        "ficheiro": e.get("subtask_name") or e.get("gcode_file") or "",
        "progresso": e.get("mc_percent"),
        "restante_min": e.get("mc_remaining_time"),
        "camada": e.get("layer_num"), "camadas": e.get("total_layer_num"),
        "bico": e.get("nozzle_temper"), "mesa": e.get("bed_temper"),
        "erro": e.get("print_error") or 0,
        "atualizado_ha_s": round(idade) if idade is not None else None,
    }


def estado_impressora() -> str:
    """Estado da impressora 3D Bambu P1S do utilizador (só leitura): se está a imprimir,
    progresso, tempo restante e temperaturas. Não inicia, pausa nem cancela nada."""
    d = dados()
    if not d.get("ok"):
        return f"Não consegui ler a impressora: {d.get('motivo')}"
    partes = [f"Impressora {d['estado']}"]
    if d["ficheiro"]:
        partes.append(f"ficheiro '{d['ficheiro']}'")
    if d["progresso"] is not None and d["estado"] in ("a imprimir", "em pausa", "a preparar"):
        partes.append(f"{d['progresso']}% feito")
        if d["restante_min"] is not None:
            partes.append(f"faltam cerca de {d['restante_min']} min")
        if d["camada"] is not None and d["camadas"]:
            partes.append(f"camada {d['camada']}/{d['camadas']}")
    if d["bico"] is not None and d["mesa"] is not None:
        partes.append(f"bico {round(d['bico'])} °C, mesa {round(d['mesa'])} °C")
    if d["erro"]:
        partes.append(f"código de erro {d['erro']}")
    return ", ".join(partes) + "."
