"""Temporizadores e alarmes persistentes.

Estado: módulo novo (Fase 1). Guarda em dados/temporizadores.json (fora do Git)
com escrita atómica, por isso sobrevive a reinícios. Uma thread leve acorda de
1 em 1 s, sem gastar tokens. O que expira com o programa desligado dispara no
arranque marcado como "atrasado".

Contrato JSON para o HUD (servido por face_state):
  GET /api/temporizadores -> {"agora": iso, "itens": [item...]}
  GET /api/eventos?desde=N -> {"ultimo": N, "eventos": [evento...]}
  item   = {id, tipo: temporizador|alarme, rotulo, ate_iso, restante_s, estado}
  evento = {seq, tipo: "temporizador_fim", id, rotulo, atrasado, ts_iso}
"""
import json
import os
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

FICHEIRO = Path(__file__).parent / "dados" / "temporizadores.json"
MAX_ATIVOS = 50
MAX_SEGUNDOS = 30 * 24 * 3600
_lock = threading.RLock()
_itens: list[dict] = []
_eventos: list[dict] = []
_seq = 0
_prox_id = 1
callback = None  # callback(evento) – definido no main.py (cara + voz)
_agora = time.time  # substituível nos testes


def _guardar():
    FICHEIRO.parent.mkdir(exist_ok=True)
    tmp = FICHEIRO.with_suffix(".tmp")
    tmp.write_text(json.dumps({"prox_id": _prox_id, "itens": _itens}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FICHEIRO)


def carregar():
    """Lê o ficheiro e dispara o que expirou durante o desligamento."""
    global _itens, _prox_id
    with _lock:
        try:
            d = json.loads(FICHEIRO.read_text(encoding="utf-8"))
            _itens = [i for i in d.get("itens", []) if i.get("estado") == "ativo"]
            _prox_id = int(d.get("prox_id", 1))
        except (OSError, ValueError):
            _itens, _prox_id = [], 1  # ficheiro em falta ou estragado: recomeça limpo
    _verificar(atrasado=True)


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _criar(tipo: str, ate: float, rotulo: str) -> dict:
    global _prox_id
    with _lock:
        if len(_itens) >= MAX_ATIVOS:
            raise ValueError(f"Já há {MAX_ATIVOS} ativos. Cancela alguns.")
        item = {"id": _prox_id, "tipo": tipo, "rotulo": (rotulo or "").strip()[:80] or tipo,
                "ate": ate, "estado": "ativo"}
        _prox_id += 1
        _itens.append(item)
        _guardar()
        return item


def _vista(i: dict) -> dict:
    return {"id": i["id"], "tipo": i["tipo"], "rotulo": i["rotulo"], "ate_iso": _iso(i["ate"]),
            "restante_s": max(0, int(i["ate"] - _agora())), "estado": i["estado"]}


def _verificar(atrasado: bool = False):
    disparados = []
    with _lock:
        agora = _agora()
        for i in [x for x in _itens if x["ate"] <= agora]:
            _itens.remove(i)
            disparados.append(i)
        if disparados:
            _guardar()
    for i in disparados:
        _emitir(i, atrasado or (_agora() - i["ate"] > 60))


def _emitir(i: dict, atrasado: bool):
    global _seq
    with _lock:
        _seq += 1
        ev = {"seq": _seq, "tipo": "temporizador_fim", "id": i["id"], "rotulo": i["rotulo"],
              "atrasado": atrasado, "ts_iso": _iso(_agora())}
        _eventos.append(ev)
        del _eventos[:-50]
    if callback:
        try:
            callback(ev)
        except Exception as e:  # um erro na voz/cara nunca pode matar o relógio
            print(f"[Temporizador aviso] callback falhou: {e}")


def _loop():
    while True:
        time.sleep(1)
        try:
            _verificar()
        except Exception as e:
            print(f"[Temporizador aviso] {e}")


def iniciar():
    carregar()
    threading.Thread(target=_loop, daemon=True).start()


# ---- API para o HUD ----
def vista_lista() -> dict:
    with _lock:
        return {"agora": _iso(_agora()), "itens": [_vista(i) for i in sorted(_itens, key=lambda x: x["ate"])]}


def vista_eventos(desde: int = 0) -> dict:
    with _lock:
        return {"ultimo": _seq, "eventos": [e for e in _eventos if e["seq"] > desde]}


# ---- Ferramentas do Gemini ----
def criar_temporizador(minutos: float, rotulo: str = "") -> str:
    """Cria um temporizador (contagem decrescente). Usa para 'daqui a X minutos/horas'.

    Args:
        minutos: duração em minutos (ex.: 90 para 1h30; 0.5 para 30 s). Máximo 30 dias.
        rotulo: nome curto, ex.: "pizza".

    Returns:
        Confirmação com id e hora de fim, ou o erro.
    """
    try:
        seg = float(minutos) * 60
    except (TypeError, ValueError):
        return "Erro: 'minutos' tem de ser um número."
    if not 1 <= seg <= MAX_SEGUNDOS:
        return "Erro: duração entre 1 segundo e 30 dias."
    try:
        i = _criar("temporizador", _agora() + seg, rotulo)
    except ValueError as e:
        return f"Erro: {e}"
    return f"Temporizador #{i['id']} '{i['rotulo']}' termina às {_iso(i['ate'])[11:]}."


def criar_alarme(quando: str, rotulo: str = "") -> str:
    """Cria um alarme para uma hora do relógio. Usa para 'às 8h30', 'amanhã às 7'.

    Args:
        quando: "HH:MM" (próxima ocorrência, hoje ou amanhã) ou "AAAA-MM-DD HH:MM". Hora de Portugal.
        rotulo: nome curto, ex.: "acordar".

    Returns:
        Confirmação com id e data/hora, ou o erro.
    """
    quando = (quando or "").strip()
    agora = datetime.fromtimestamp(_agora())
    try:
        if len(quando) <= 5:
            h = datetime.strptime(quando, "%H:%M")
            alvo = agora.replace(hour=h.hour, minute=h.minute, second=0, microsecond=0)
            if alvo <= agora:
                alvo += timedelta(days=1)
        else:
            alvo = datetime.strptime(quando, "%Y-%m-%d %H:%M")
    except ValueError:
        return "Erro: formato inválido. Usa HH:MM ou AAAA-MM-DD HH:MM."
    if not 0 < (alvo - agora).total_seconds() <= MAX_SEGUNDOS:
        return "Erro: o alarme tem de ser no futuro, até 30 dias."
    try:
        i = _criar("alarme", alvo.timestamp(), rotulo)
    except ValueError as e:
        return f"Erro: {e}"
    return f"Alarme #{i['id']} '{i['rotulo']}' para {_iso(i['ate']).replace('T', ' ')}."


def listar_temporizadores() -> str:
    """Lista os temporizadores e alarmes ativos, com o tempo que falta."""
    v = vista_lista()["itens"]
    if not v:
        return "Não há temporizadores nem alarmes ativos."
    return "\n".join(f"#{i['id']} {i['tipo']} '{i['rotulo']}' – faltam {i['restante_s'] // 60} min {i['restante_s'] % 60} s (às {i['ate_iso'][11:]})" for i in v)


def cancelar_temporizador(id: int) -> str:
    """Cancela um temporizador ou alarme pelo número (usa listar_temporizadores para ver).

    Args:
        id: número do item.
    """
    with _lock:
        for i in _itens:
            if i["id"] == id:
                _itens.remove(i)
                _guardar()
                return f"#{id} '{i['rotulo']}' cancelado."
    return f"Erro: não existe #{id}."
