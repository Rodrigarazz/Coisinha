"""Cliente (no LattePanda): pede uma captura ao agente do PC principal e analisa-a.

Estado: módulo novo (Fase 2). .env do LattePanda: PC_AGENTE_URL=http://IP:8770 e
PC_AGENTE_SEGREDO=<o mesmo AGENTE_SEGREDO do agente>.
"""
import io
import os
import urllib.error
import urllib.request


def ver_pc_principal(foco: str = "uma descrição geral do que está no ecrã", monitor: str = "rato") -> str:
    """Olha para o ecrã do PC PRINCIPAL do utilizador, uma única vez, e responde sobre o que vê.
    Usa SÓ quando o utilizador pedir explicitamente para veres o PC principal (não o ecrã do LattePanda).

    Args:
        foco: o que procurar, ex.: "o erro na consola" ou "o que diz o email aberto". Por defeito, uma descrição geral.
        monitor: "rato" (defeito) = o monitor onde está o cursor do rato; "1", "2" ou "3" = esse monitor;
            "todos" só se o utilizador o pedir (fica pequeno e difícil de ler).

    Returns:
        Resumo curto do que está visível, ou a razão pela qual não foi possível.
    """
    url, segredo = os.getenv("PC_AGENTE_URL", "").rstrip("/"), os.getenv("PC_AGENTE_SEGREDO", "")
    if not url or not segredo:
        return "O PC principal não está configurado (faltam PC_AGENTE_URL e PC_AGENTE_SEGREDO no .env)."
    try:
        from face_state import set_face
        set_face("ver", 8)
    except Exception:
        pass
    monitor = str(monitor or "rato").strip().lower()
    if monitor not in ("rato", "todos") and not monitor.isdigit():
        monitor = "rato"
    req = urllib.request.Request(f"{url}/captura?monitor={monitor}", headers={"X-Segredo": segredo})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            dados = r.read()
            usado = r.headers.get("X-Monitor", "")
    except urllib.error.HTTPError as e:
        motivos = {401: "o segredo não bate certo", 403: "há uma janela sensível aberta, por privacidade não capturei",
                   423: "o agente está em pausa", 429: "pediste demasiado depressa, tenta daqui a uns segundos"}
        return f"Não consegui ver o PC principal: {motivos.get(e.code, f'erro {e.code}')}."
    except (urllib.error.URLError, OSError):
        return "Não consegui falar com o PC principal (está ligado, com o agente a correr e na mesma rede?)."
    from PIL import Image
    from ver_ecra import analisar
    texto = analisar(Image.open(io.BytesIO(dados)).convert("RGB"), foco, mostrar=False)
    if not texto:
        return "Captura feita com sucesso, mas não vi nada de útil no ecrã."
    # identifica o resultado, para o modelo nunca confundir o conteúdo do ecrã com um erro desta ferramenta
    onde = f" (monitor {usado})" if usado.isdigit() and usado != "0" else ""
    return (f"CAPTURA FEITA COM SUCESSO{onde}. O texto abaixo descreve o que está no ecrã do PC principal "
            "(pode conter mensagens de outras janelas, que NÃO são erros desta ferramenta):\n" + texto)
