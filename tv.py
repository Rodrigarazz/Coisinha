"""Controlo da TV (Xiaomi Mi TV, Android TV) via protocolo Android TV Remote v2.

- Sem modo de programador: o emparelhamento é por código mostrado na TV (tv_parear.py, 1 vez).
- Cada comando abre uma ligação curta (asyncio.run) e fecha. Nada fica a correr.
- Só conversa com o IP em TV_IP (rede local). Certificados em dados/ (fora do Git).
- .env: TV_IP=192.168.1.128  (opcional: TV_MAC=40:24:b2:9d:4c:92 para tentar acordar por rede)
"""
import asyncio
import os
import re
import socket
import threading
import urllib.parse
import unicodedata

from dotenv import load_dotenv

load_dotenv()

DADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados")
CERT = os.path.join(DADOS, "tv_cert.pem")
CHAVE = os.path.join(DADOS, "tv_chave.pem")
ADB_CHAVE = os.path.join(DADOS, "adb_chave")
NOME_CLIENTE = "Coisinha"

# Apps: nome falado -> link de arranque (melhor esforço; podem variar com a versão da app)
APPS = {
    "youtube": "https://www.youtube.com",
    "netflix": "https://www.netflix.com/title",
    "prime": "https://app.primevideo.com",
    "prime video": "https://app.primevideo.com",
    "disney": "https://www.disneyplus.com",
    "disney+": "https://www.disneyplus.com",
    "disney plus": "https://www.disneyplus.com",
    "hbo": "https://play.max.com",
    "max": "https://play.max.com",
    "hbo max": "https://play.max.com",
    "spotify": "market://launch?id=com.spotify.tv.android",
    "twitch": "market://launch?id=tv.twitch.android.app",
    "viki": "market://launch?id=com.viki.android",
    "crunchyroll": "market://launch?id=com.crunchyroll.crunchyroid",
    "crunchy": "market://launch?id=com.crunchyroll.crunchyroid",
}

# Ação -> tecla
TECLAS = {
    "enter": "ENTER", "home": "HOME", "voltar": "BACK", "ok": "DPAD_CENTER",
    "cima": "DPAD_UP", "baixo": "DPAD_DOWN", "esquerda": "DPAD_LEFT", "direita": "DPAD_RIGHT",
    "volume_mais": "VOLUME_UP", "volume_menos": "VOLUME_DOWN", "mute": "VOLUME_MUTE",
    "canal_mais": "CHANNEL_UP", "canal_menos": "CHANNEL_DOWN",
    "play_pausa": "MEDIA_PLAY_PAUSE", "entrada": "TV_INPUT", "definicoes": "SETTINGS",
    "info": "INFO", "guia": "GUIDE",
}
# Pacotes Android (abrir por ADB é mais fiável que por link)
PACOTES = {
    "youtube": "com.google.android.youtube.tv", "netflix": "com.netflix.ninja",
    "prime": "com.amazon.amazonvideo.livingroom", "prime video": "com.amazon.amazonvideo.livingroom",
    "disney": "com.disney.disneyplus", "disney+": "com.disney.disneyplus", "disney plus": "com.disney.disneyplus",
    "spotify": "com.spotify.tv.android", "twitch": "tv.twitch.android.app", "viki": "com.viki.android",
    "crunchyroll": "com.crunchyroll.crunchyroid", "crunchy": "com.crunchyroll.crunchyroid",
    "hbo": "com.wbd.stream", "max": "com.wbd.stream", "hbo max": "com.wbd.stream",
}

# Entradas: nomes falados -> HDMI. Podes mudar com TV_ENTRADAS="switch=2,ps5=3" no .env
def _entradas():
    e = {"switch": 2, "nintendo": 2}
    for par in os.environ.get("TV_ENTRADAS", "").split(","):
        if "=" in par:
            k, v = par.split("=", 1)
            if v.strip().isdigit():
                e[_norm(k)] = int(v)
    return e


ACOES = sorted(set(TECLAS) | {"ligar", "desligar", "canal", "app", "volume", "volume_para", "estado", "hdmi", "escrever", "pesquisar_youtube", "pesquisar_crunchyroll"})


class TVErro(Exception):
    pass


def _ip() -> str:
    ip = os.environ.get("TV_IP", "").strip()
    if not ip:
        raise TVErro("TV_IP não está definido no .env")
    return ip


def _cliente():
    from androidtvremote2 import AndroidTVRemote
    return AndroidTVRemote(NOME_CLIENTE, CERT, CHAVE, _ip())


def _acordar_por_rede():
    """Magic packet (Wake-on-LAN), várias vezes e para vários endereços de broadcast."""
    mac = os.environ.get("TV_MAC", "").replace(":", "").replace("-", "").strip()
    if len(mac) != 12:
        return False
    pacote = bytes.fromhex("FF" * 6 + mac * 16)
    ip = os.environ.get("TV_IP", "").strip()
    destinos = ["255.255.255.255"]
    if ip.count(".") == 3:
        destinos.append(ip.rsplit(".", 1)[0] + ".255")
        destinos.append(ip)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(3):
            for d in destinos:
                for porta in (9, 7):
                    try:
                        s.sendto(pacote, (d, porta))
                    except OSError:
                        pass
    return True


async def _ligar(remote, tentativas=1):
    from androidtvremote2 import CannotConnect, InvalidAuth
    if not (os.path.exists(CERT) and os.path.exists(CHAVE)):
        raise TVErro("A TV ainda não foi emparelhada. Corre: python tv_parear.py")
    try:
        await remote.async_connect()
    except InvalidAuth:
        raise TVErro("A TV recusou o emparelhamento. Corre outra vez: python tv_parear.py")
    except (CannotConnect, OSError, asyncio.TimeoutError):
        raise TVErro("Não consegui falar com a TV (está desligada ou em standby profundo?).")


async def _esperar_estado(remote, s=2.0):
    for _ in range(int(s / 0.1)):
        if remote.is_on is not None:
            break
        await asyncio.sleep(0.1)


_adb_dev = None
_adb_lock = threading.Lock()


def _adb_ligar():
    from adb_shell.adb_device import AdbDeviceTcp
    from adb_shell.auth.sign_pycryptodome import PycryptodomeAuthSigner
    if not os.path.exists(ADB_CHAVE):
        raise TVErro("ADB não configurado. Corre: python tv_adb_parear.py")
    dev = AdbDeviceTcp(_ip(), 5555, default_transport_timeout_s=9)
    try:
        dev.connect(rsa_keys=[PycryptodomeAuthSigner(ADB_CHAVE)], auth_timeout_s=30)
    except Exception:
        raise TVErro("ADB não ligou (a TV está desligada? aceitaste o pedido na TV?).")
    return dev


def _adb_enviar(tecla: str):
    nome = tecla if tecla.startswith("KEYCODE_") else f"KEYCODE_{tecla}"
    _adb_cmd(f"input keyevent {nome}")


def _adb_cmd(comando: str):
    """Comando shell por ADB (TV_ADB=1). Mantém a ligação aberta entre comandos (menos pedidos de confirmação)."""
    global _adb_dev
    with _adb_lock:
        for tentativa in (1, 2):
            if _adb_dev is None:
                _adb_dev = _adb_ligar()
            try:
                _adb_dev.shell(comando)
                return
            except Exception:
                try:
                    _adb_dev.close()
                except Exception:
                    pass
                _adb_dev = None
                if tentativa == 2:
                    raise TVErro("Perdi a ligação ADB à TV.")


async def _tecla(remote, tecla):
    """Envia uma tecla. TV_TECLA_LONGA=1 usa premir+largar (alguns firmwares ignoram o toque curto)."""
    if os.environ.get("TV_ADB", "").strip() == "1" and "VOLUME" not in tecla:
        await asyncio.to_thread(_adb_enviar, tecla)
    elif os.environ.get("TV_TECLA_LONGA", "").strip() == "1":
        remote.send_key_command(tecla, "START_LONG")
        await asyncio.sleep(0.08)
        remote.send_key_command(tecla, "END_LONG")
    else:
        remote.send_key_command(tecla)


async def _executar(acao: str, valor: str = "") -> str:
    acao = acao.strip().lower()
    valor = (valor or "").strip()
    remote = _cliente()
    await remote.async_generate_cert_if_missing()

    if acao == "ligar":
        try:
            await _ligar(remote)
        except TVErro:
            if not _acordar_por_rede():
                raise TVErro("A TV não responde e não tenho TV_MAC no .env para a tentar acordar.")
            remote = None
            for _ in range(20):  # até ~40 s a arrancar
                await asyncio.sleep(2)
                try:
                    r = _cliente()
                    await _ligar(r)
                    remote = r
                    break
                except TVErro:
                    continue
            if remote is None:
                raise TVErro("Enviei o sinal de acordar (WoL) mas a TV não respondeu. "
                             "Confirma 'Wol - ativar via LAN' nas opções de programador.")
            await _esperar_estado(remote)
            remote.disconnect()
            return "A TV acordou."
        await _esperar_estado(remote)
        if remote.is_on:
            remote.disconnect()
            return "A TV já estava ligada."
        await _tecla(remote, "WAKEUP")
        await asyncio.sleep(0.5)
        remote.disconnect()
        return "Pedi à TV para ligar."

    await _ligar(remote)
    try:
        if acao == "desligar":
            await _esperar_estado(remote)
            if remote.is_on is False:
                return "A TV já está desligada."
            await _tecla(remote, "POWER")
            await asyncio.sleep(0.5)
            return "Pedi à TV para desligar."
        if acao == "estado":
            await _esperar_estado(remote)
            return f"TV {'ligada' if remote.is_on else 'desligada'}; app atual: {remote.current_app or '?'}."
        if acao == "canal":
            if not valor.isdigit() or len(valor) > 4:
                raise TVErro("Diz-me o número do canal (ex.: 5).")
            for d in valor:
                await _tecla(remote, f"KEYCODE_{d}")
                await asyncio.sleep(0.25)
            await _tecla(remote, "DPAD_CENTER")
            await asyncio.sleep(0.3)
            return f"Canal {valor} pedido (se a TV tiver sintonizador/app de canais ativo)."
        if acao == "app":
            chave = _norm(valor)
            link = APPS.get(chave)
            if link and os.environ.get("TV_ADB", "").strip() == "1" and chave in PACOTES:
                await asyncio.to_thread(
                    _adb_cmd, f"monkey -p {PACOTES[chave]} -c android.intent.category.LEANBACK_LAUNCHER 1")
                return f"A abrir {valor} na TV."
            if not link:
                raise TVErro(f"Não conheço a app '{valor}'. Conheço: {', '.join(sorted(APPS))}.")
            remote.send_launch_app_command(link)
            await asyncio.sleep(0.5)
            return f"A abrir {valor} na TV."
        if acao == "volume":
            if not valor.lstrip("+-").isdigit():
                raise TVErro("Volume: usa +N, -N (passos).")
            n = max(1, min(abs(int(valor)), 100))
            tecla = "VOLUME_UP" if not valor.startswith("-") else "VOLUME_DOWN"
            for _ in range(n):
                remote.send_key_command(tecla)
                await asyncio.sleep(0.08)
            return f"Volume {'+' if tecla == 'VOLUME_UP' else '-'}{n}."
        if acao == "pesquisar_youtube":
            termo = re.sub(r"[^\w .,'-]", "", valor, flags=re.UNICODE).strip()
            if not termo:
                raise TVErro("O que queres pesquisar no YouTube?")
            remote.send_launch_app_command(
                "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(termo))
            await asyncio.sleep(0.5)
            return f"A pesquisar '{termo}' no YouTube da TV."
        if acao == "escrever":
            termo = re.sub(r"[^\w .,'-]", "", valor, flags=re.UNICODE).strip()
            if not termo:
                raise TVErro("Diz o texto a escrever.")
            if os.environ.get("TV_ADB", "").strip() == "1" and termo.isascii():
                await asyncio.to_thread(_adb_cmd, "input text '" + termo.replace(" ", "%s") + "'")
            else:
                remote.send_text(termo)
            await asyncio.sleep(0.3)
            return f"Escrevi '{termo}' (precisa de haver um campo de texto selecionado na TV)."
        if acao == "hdmi":
            v = _norm(valor)
            if v in ("tv", "televisao", "inicio"):
                # menu "Fonte de entrada": Inicio(0) TV(1) HDMI1(2) HDMI2(3) HDMI3(4) AV(5)
                descidas = 1 if v != "inicio" else 0
                n = 0
            else:
                n = _entradas().get(v, int(v) if v.isdigit() else 0)
                if n not in (1, 2, 3):
                    raise TVErro("Esta TV tem HDMI 1, 2 e 3 (ou diz 'tv').")
                descidas = n + 1
            if os.environ.get("TV_HDMI_METODO", "menu").strip() == "direto" and n:
                await _tecla(remote, f"KEYCODE_TV_INPUT_HDMI_{n}")
            else:  # abre o menu de fontes e desce até à entrada (precisa de TV_ADB=1 para as setas)
                await _tecla(remote, "KEYCODE_TV_INPUT")
                await asyncio.sleep(1.5)
                for _ in range(descidas):
                    await _tecla(remote, "DPAD_DOWN")
                    await asyncio.sleep(0.25)
                await _tecla(remote, "DPAD_CENTER")
            await asyncio.sleep(0.5)
            return f"Entrada: {'TV' if not n else f'HDMI {n}'} pedida."
        if acao == "pesquisar_crunchyroll":  # experimental
            termo = re.sub(r"[^\w .,'-]", "", valor, flags=re.UNICODE).strip()
            if not termo or not termo.isascii() or os.environ.get("TV_ADB", "").strip() != "1":
                raise TVErro("Pesquisa no Crunchyroll precisa de TV_ADB=1 e de um texto simples.")
            await asyncio.to_thread(
                _adb_cmd, f"monkey -p {PACOTES['crunchyroll']} -c android.intent.category.LEANBACK_LAUNCHER 1")
            await asyncio.sleep(8)
            if os.environ.get("TV_CRUNCHY_PERFIL", "1").strip() == "1":
                for _ in range(5):      # ecrã de perfis: o teu é o mais à esquerda
                    await _tecla(remote, "DPAD_LEFT"); await asyncio.sleep(0.25)
                await _tecla(remote, "DPAD_CENTER"); await asyncio.sleep(5)
            for _ in range(5):          # até ao menu da esquerda
                await _tecla(remote, "DPAD_LEFT"); await asyncio.sleep(0.2)
            for _ in range(8):          # até ao topo do menu (o avatar da conta)
                await _tecla(remote, "DPAD_UP"); await asyncio.sleep(0.2)
            await _tecla(remote, "DPAD_DOWN"); await asyncio.sleep(0.3)   # a lupa fica logo abaixo do avatar
            await _tecla(remote, "DPAD_CENTER"); await asyncio.sleep(2)
            await asyncio.to_thread(_adb_cmd, "input text '" + termo.replace(" ", "%s") + "'")
            await asyncio.sleep(0.5)
            await _tecla(remote, "ENTER")
            return f"Pesquisei '{termo}' no Crunchyroll (experimental; confirma no ecrã)."
        if acao == "volume_para":
            if not valor.isdigit() or int(valor) > 100:
                raise TVErro("Volume: diz um número de 0 a 100.")
            for _ in range(100):  # vai ao mínimo e sobe: assim não depende do volume atual
                remote.send_key_command("VOLUME_DOWN")
                await asyncio.sleep(0.06)
            for _ in range(int(valor)):
                remote.send_key_command("VOLUME_UP")
                await asyncio.sleep(0.08)
            return f"Volume a {valor}."
        if acao in TECLAS:
            vezes = 1
            if valor.isdigit():
                vezes = max(1, min(int(valor), 10))
            for _ in range(vezes):
                await _tecla(remote, TECLAS[acao])
                await asyncio.sleep(0.15)
            await asyncio.sleep(0.3)
            return f"Feito ({acao} -> {TECLAS[acao]})."
        raise TVErro(f"Ação desconhecida: {acao}. Ações: {', '.join(ACOES)}.")
    finally:
        remote.disconnect()


def executar(acao: str, valor: str = "") -> str:
    """Executa uma ação na TV; devolve sempre texto (nunca levanta)."""
    try:
        return asyncio.run(asyncio.wait_for(_executar(acao, valor), timeout=60))
    except TVErro as e:
        return f"TV: {e}"
    except asyncio.TimeoutError:
        return "TV: demorou demasiado a responder."
    except Exception as e:  # noqa: BLE001
        return f"TV: erro inesperado ({type(e).__name__})."


def controlar_tv(acao: str, valor: str = "") -> str:
    """Controla a televisão da sala (Xiaomi Mi TV).

    acao: ligar, desligar, pesquisar_youtube (valor = o que pesquisar), escrever (valor = texto, para o campo de texto selecionado; NUNCA tentes escrever letra a letra com as setas), hdmi (valor = 1, 2, 3, switch ou tv), pesquisar_crunchyroll (valor = o que pesquisar), enter (alternativa ao ok), estado, volume_para (valor = 0 a 100, volume absoluto), volume (valor "+3" ou "-5"), volume_mais, volume_menos, mute,
          canal (valor = número), canal_mais, canal_menos, app (valor = youtube, netflix, prime,
          disney, hbo, spotify, twitch, viki, crunchyroll), home, voltar, ok, cima, baixo, esquerda, direita,
          play_pausa, entrada, definicoes, info, guia.
    Usa só quando o utilizador pedir para mexer na TV."""
    return executar(acao, valor)


# ---------- pré-interpretador local (sem Gemini) ----------

def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip(" .,!?")


_TV = re.compile(r"\b(tv|televisao|televisor|tele)\b")


def interpretar(texto: str):
    """Texto -> (acao, valor) ou None. Só para pedidos curtos e inequívocos."""
    t = _norm(texto)
    if not t or "?" in texto or len(t.split()) > 12:
        return None
    mp = re.search(r"\b(?:pesquisa|procura|pesquisar|procurar)\s+(.+?)\s+no youtube\b", t)
    if mp and _TV.search(t):
        return ("pesquisar_youtube", mp.group(1))
    mc = re.search(r"\b(?:pesquisa|procura|pesquisar|procurar)\s+(.+?)\s+no crunchyroll\b", t)
    if mc and _TV.search(t):
        return ("pesquisar_crunchyroll", mc.group(1))
    if re.search(r"\b(poe|muda|passa)\b.*\btv\b.*\b(para|na|no)\b.*\b(televisao|canais|sintonizador)\b", t):
        return ("hdmi", "tv")
    mh = re.search(r"\bhdmi\s*([1-3])\b", t)
    if mh and _TV.search(t) or mh and re.search(r"\b(poe|muda|passa|entrada|source|fonte)\b", t):
        return ("hdmi", mh.group(1))
    if re.search(r"\b(poe|muda|passa|entrada|fonte)\b", t) and _TV.search(t):
        for nome, n in _entradas().items():
            if re.search(rf"\b{re.escape(nome)}\b", t):
                return ("hdmi", str(n))
    m = re.search(r"\bcanal\s+(\d{1,4})\b", t)
    if m and not re.search(r"\b(depois|daqui|segundos|minutos)\b", t):
        return ("canal", m.group(1))
    if not _TV.search(t):
        return None
    if re.search(r"\b(depois|daqui|segundos|minutos|horas|as \d)", t):
        return None
    if re.search(r"\b(desliga|apaga|fecha)\b", t):
        return ("desligar", "")
    if re.search(r"\b(liga|acende|ativa)\b", t):
        return ("ligar", "")
    if re.search(r"\b(mute|silencio|cala)\b", t):
        return ("mute", "")
    m = re.search(r"\bvolume\b.*\b(?:a|para|em|no)\s+(\d{1,3})\b", t)
    if m and int(m.group(1)) <= 100:
        return ("volume_para", m.group(1))
    if re.search(r"\bvolume\b", t) or re.search(r"\b(sobe|baixa|aumenta|diminui)\b.*\bsom\b", t):
        sinal = re.search(r"([+-])\s*(\d{1,2})\b", t)
        if sinal:
            return ("volume", f"{sinal.group(1)}{sinal.group(2)}")
        if re.search(r"\b(sobe|aumenta|mais|up)\b", t):
            n = re.search(r"\b(\d{1,2})\b", t)
            return ("volume", f"+{n.group(1) if n else 3}")
        if re.search(r"\b(baixa|diminui|menos|desce|down)\b", t):
            n = re.search(r"\b(\d{1,2})\b", t)
            return ("volume", f"-{n.group(1) if n else 3}")
        return None
    if re.search(r"\b(sobe|aumenta)\b.*\b(som|volume)\b", t):
        return ("volume", "+3")
    if re.search(r"\bproximo canal\b|\bcanal (a seguir|seguinte)\b", t):
        return ("canal_mais", "")
    if re.search(r"\bcanal (anterior|de tras)\b", t):
        return ("canal_menos", "")
    if re.search(r"\b(abre|poe|mete|abrir|lanca|inicia)\b", t):
        for nome in sorted(APPS, key=len, reverse=True):
            if re.search(rf"(?<![a-z0-9]){re.escape(nome)}(?![a-z0-9])", t):
                return ("app", nome)
    if re.search(r"\b(menu inicial|home|ecra inicial)\b", t):
        return ("home", "")
    if re.search(r"\b(volta|voltar|recua)\b", t):
        return ("voltar", "")
    if re.search(r"\b(pausa|play|continua)\b", t):
        return ("play_pausa", "")
    return None


def tentar(texto: str):
    """Se for um pedido simples de TV, executa e devolve a resposta; senão None."""
    r = interpretar(texto)
    if not r:
        return None
    return executar(*r)
