"""Estado da cara da Coisinha. Uso: iniciar(); set_face("pensa"); falar(texto)."""
import json
import candidaturas
import temporizadores
from typing import TypedDict
import threading
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).parent / "cara"
PORTA = 8765
_estado = {"estado": "normal", "ate": 0.0}
_bloqueio_ate = 0.0   # enquanto uma sequência do modelo corre, o resto não mexe na cara
_seq_id = 0
hook_log = None   # o main.py liga isto ao log da Drive


def _reg(msg: str):
    print(f"[cara] {msg}")
    if hook_log:
        try:
            hook_log(msg)
        except Exception:
            pass

ROUPAS = ["gorro", "oculos_professor", "oculos_sol"]
AMBIENTES = ["chuva", "neve", "sol", "noite"]
CENAS = ["impressora", "email", "estudo", "mecanica"]
_look = {"roupa": [], "ambiente": "", "cena": ""}


def set_cena(cena: str = ""):
    """Cena do HUD v2 (hud2.html). "" = voltar à cara."""
    _look["cena"] = cena if cena in CENAS else ""

EXPRESSOES = [
    "normal", "ouvir", "pensa", "ver", "foco", "erro", "feito", "dormir", "musica", "alerta",
    "confuso", "falar", "sorriso", "oculos", "orgulho", "bocejo", "pisca", "surpresa",
    "preocupado", "fechado",
]


def set_face(estado: str, segundos: float = 0.0, _forcar: bool = False):
    """Muda a cara. Com 'segundos', volta sozinha a 'normal' passado esse tempo."""
    if time.time() < _bloqueio_ate and not _forcar:
        return
    _estado["estado"] = estado
    _estado["ate"] = time.time() + segundos if segundos else 0.0


def falar(texto: str):
    """Boca a mexer enquanto 'fala' (duração estimada pelo tamanho do texto)."""
    set_face("falar", min(20.0, max(1.2, len(texto) * 0.055)))


def mudar_cara(estados: list[str], segundos_cada: float = 3.0) -> str:
    """Muda a expressão da cara do Rodrigo no ecrã, de verdade (não basta descrever em texto).

    Usa sempre que o utilizador pedir uma expressão ou uma sequência de expressões.

    Args:
        estados: expressões por ordem (máx. 10). Valores aceites: normal, ouvir, pensa, ver,
            foco, erro, feito, dormir, musica, alerta, confuso, falar, sorriso, oculos,
            orgulho, bocejo, pisca, surpresa, preocupado, fechado.
        segundos_cada: duração de cada expressão em segundos (0.5 a 30).

    Returns:
        Texto a confirmar o que vai ser mostrado, ou o erro.
    """
    if isinstance(estados, str):
        estados = [estados]
    seg = float(segundos_cada)
    r = _tocar([{"estado": str(e).strip().lower(), "segundos": seg} for e in (estados or [])[:10]], False)
    _reg(f"mudar_cara({estados}, {segundos_cada}) -> {r}")
    return r


class Passo(TypedDict, total=False):
    estado: str
    roupa: list[str]
    ambiente: str
    segundos: float


def sequencia(passos: list[Passo], manter_ultimo: bool = False) -> str:
    """ÚNICA ferramenta para mudar a cara no ecrã: expressão, roupa e ambiente, agora ou por fases.
    Chama-a SEMPRE que o utilizador pedir uma expressão, acessório ou ambiente, mesmo para uma
    só coisa (lista com 1 passo). Para pedidos com fases ("depois", "a seguir", "no fim") faz
    UMA chamada com um passo por fase, pela ordem pedida. Nunca descrevas isto só em texto.

    Cada passo tem campos opcionais; o que não indicares fica como estava:
      estado: expressão (normal, ouvir, pensa, ver, foco, erro, feito, dormir, musica, alerta,
          confuso, falar, sorriso, oculos, orgulho, bocejo, pisca, surpresa, preocupado, fechado);
      roupa: lista COMPLETA de acessórios que devem ficar postos (gorro, oculos_professor,
          oculos_sol); [] tira todos. Para acrescentar um, repete os que já estavam;
      ambiente: chuva, neve, sol, noite; "" tira o ambiente;
      segundos: duração do passo (0.5 a 30). Sem 'estado' o passo é instantâneo.
    Roupa e ambiente são independentes: só os mudes se o utilizador os pedir.

    Exemplos:
      "põe neve" -> [{"ambiente": "neve"}]
      "sorri 3 segundos" -> [{"estado": "sorriso", "segundos": 3}]
      "tira tudo" -> [{"roupa": [], "ambiente": ""}]
      "sol e óculos de sol, depois dormir, depois falar, depois música com gorro e noite" ->
        [{"estado":"sorriso","roupa":["oculos_sol"],"ambiente":"sol","segundos":3},
         {"estado":"dormir","segundos":3}, {"estado":"falar","segundos":3},
         {"estado":"musica","roupa":["gorro"],"ambiente":"noite","segundos":3}]  com manter_ultimo=true

    Args:
        passos: lista de passos (máx. 12), pela ordem em que acontecem.
        manter_ultimo: True se a última expressão deve ficar no fim (em vez de voltar ao normal).

    Returns:
        Texto a confirmar o que vai acontecer, ou o erro.
    """
    print(f"[cara] chamada sequencia: {passos!r} manter_ultimo={manter_ultimo!r}")
    try:
        r = _tocar(list(passos or []), bool(manter_ultimo))
    except Exception as e:  # mostra a causa real em vez de um 'erro interno' vago
        import traceback
        traceback.print_exc()
        return f"Erro: {type(e).__name__}: {e}"
    _reg(f"sequencia({passos}, manter_ultimo={manter_ultimo}) -> {r}")
    return r


def _tocar(passos: list, manter_ultimo: bool) -> str:
    global _bloqueio_ate, _seq_id
    if not passos or len(passos) > 12:
        return "Erro: indica entre 1 e 12 passos."
    limpos = []
    for p in passos:
        item = {}
        if p.get("estado"):
            e = str(p["estado"]).strip().lower()
            if e not in EXPRESSOES:
                return f"Erro: expressão inválida {e!r}. Válidas: {', '.join(EXPRESSOES)}"
            item["estado"] = e
        if p.get("roupa") is not None:
            r = [p["roupa"]] if isinstance(p["roupa"], str) else list(p["roupa"])
            r = [str(x).strip().lower() for x in r]
            if any(x not in ROUPAS for x in r):
                return f"Erro: roupa inválida {r}. Válidas: {', '.join(ROUPAS)}"
            item["roupa"] = r
        if p.get("ambiente") is not None:
            amb = str(p["ambiente"]).strip().lower()
            if amb and amb not in AMBIENTES:
                return f"Erro: ambiente inválido {amb!r}. Válidos: {', '.join(AMBIENTES)}"
            item["ambiente"] = amb
        if not item:
            return "Erro: cada passo precisa de estado, roupa ou ambiente."
        seg = p.get("segundos")
        item["segundos"] = (min(30.0, max(0.5, float(seg or 3.0))) if "estado" in item
                            else min(30.0, max(0.0, float(seg or 0.0))))
        limpos.append(item)
    total = sum(i["segundos"] for i in limpos)
    com_estado = any("estado" in i for i in limpos)
    _seq_id += 1
    meu_id = _seq_id

    def _passo(it, ultimo):
        if "estado" in it:
            set_face(it["estado"], 0.0 if ultimo else it["segundos"], _forcar=True)
        if "roupa" in it or "ambiente" in it:
            set_look(it.get("roupa"), it.get("ambiente"))

    if total == 0:                      # só roupa/ambiente: aplica já, sem thread nem bloqueio
        for it in limpos:
            _passo(it, False)
        return "Feito: " + _descrever(limpos)
    _bloqueio_ate = time.time() + total + 0.5

    def _correr():
        global _bloqueio_ate
        for k, it in enumerate(limpos):
            if _seq_id != meu_id:
                return
            _passo(it, manter_ultimo and k == len(limpos) - 1 and "estado" in it)
            if it["segundos"]:
                time.sleep(it["segundos"])
        if _seq_id == meu_id:
            _bloqueio_ate = 0.0
            if com_estado and not manter_ultimo:
                set_face("normal", _forcar=True)

    threading.Thread(target=_correr, daemon=True).start()
    return f"A executar {len(limpos)} passos ({total:g}s): " + _descrever(limpos)


def _descrever(passos: list) -> str:
    return " > ".join(
        "+".join(filter(None, [i.get("estado"), ",".join(i["roupa"]) if i.get("roupa") else
                  ("sem roupa" if "roupa" in i else ""), i.get("ambiente") or
                  ("sem ambiente" if "ambiente" in i else "")])) for i in passos)


def set_look(roupa: list | None = None, ambiente: str | None = None):
    """Acessórios e ambiente. None = não mexe; [] ou "" = tirar tudo."""
    if roupa is not None:
        _look["roupa"] = [r for r in roupa if r in ROUPAS]
    if ambiente is not None:
        _look["ambiente"] = ambiente if ambiente in AMBIENTES else ""


def vestir(roupa: list[str]) -> str:
    """Põe ou tira acessórios na cara. Só mexe na roupa, nunca no ambiente.
    Usa apenas quando o utilizador pedir acessórios explicitamente. Define a roupa COMPLETA:
    o que não indicares é retirado; roupa=[] tira tudo.

    Args:
        roupa: acessórios pedidos: gorro, oculos_professor, oculos_sol. Podes combinar vários.

    Returns:
        Texto a confirmar a roupa nova, ou o erro.
    """
    if isinstance(roupa, str):
        roupa = [roupa]
    roupa = [str(r).strip().lower() for r in (roupa or [])]
    invalidos = [r for r in roupa if r not in ROUPAS]
    if invalidos:
        return f"Erro: roupa inválida {invalidos}. Válidas: {', '.join(ROUPAS)}."
    set_look(roupa=roupa)
    _reg(f"vestir({roupa})")
    return f"Roupa: {', '.join(roupa) or 'nenhuma'}."


def mudar_ambiente(ambiente: str) -> str:
    """Muda o ambiente do ecrã (efeito visual por trás/por cima da cara). Só mexe no ambiente,
    nunca na roupa. Usa apenas quando o utilizador pedir esse ambiente explicitamente.

    Args:
        ambiente: chuva, neve, sol ou noite. Vazio ("") tira o ambiente.

    Returns:
        Texto a confirmar o ambiente novo, ou o erro.
    """
    ambiente = (ambiente or "").strip().lower()
    if ambiente and ambiente not in AMBIENTES:
        return f"Erro: ambiente inválido {ambiente!r}. Válidos: {', '.join(AMBIENTES)}."
    set_look(ambiente=ambiente)
    _reg(f"mudar_ambiente({ambiente!r})")
    return f"Ambiente: {ambiente or 'nenhum'}."


def _atual() -> dict:
    if _estado["ate"] and time.time() > _estado["ate"]:
        set_face("normal")
    tema = "dia" if 7 <= datetime.now().hour < 19 else "noite"
    return {"estado": _estado["estado"], "tema": tema, **_look}


_HOSTS_OK = {f"127.0.0.1:{PORTA}", f"localhost:{PORTA}"}


class _H(SimpleHTTPRequestHandler):
    def _json(self, obj, code=200):
        corpo = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _bytes(self, dados, tipo="text/html; charset=utf-8"):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        try:
            p = self.path.split("?")[0]
            if p == "/estado":
                self._json(_atual())
            elif p == "/api/impressora":
                import bambu
                self._json(bambu.dados())
            elif p == "/api/temporizadores":
                self._json(temporizadores.vista_lista())
            elif p == "/api/eventos":
                q = self.path.partition("?")[2]
                desde = int(q.split("desde=")[1].split("&")[0]) if "desde=" in q and q.split("desde=")[1].split("&")[0].isdigit() else 0
                self._json(temporizadores.vista_eventos(desde))
            elif p == "/candidaturas":
                if candidaturas.HTML.exists():
                    self._bytes(candidaturas.HTML.read_bytes())
                else:
                    self.send_error(404, "candidaturas.html não encontrado")
            elif p == "/api/candidaturas":
                self._json(candidaturas.listar())
            elif p.startswith("/api/candidaturas/") and p.endswith("/cv"):
                dados = candidaturas.cv_html(p[len("/api/candidaturas/"):-len("/cv")].strip("/"))
                if dados is None:
                    self.send_error(404, "CV não encontrado")
                else:
                    self._bytes(dados)
            else:
                super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_POST(self):
        try:
            p = self.path.split("?")[0]
            # só aceita pedidos feitos a partir da própria página local
            origem = self.headers.get("Origin")
            if self.headers.get("Host") not in _HOSTS_OK or (origem and origem not in {f"http://{h}" for h in _HOSTS_OK}):
                self.send_error(403, "Origem não permitida")
                return
            if p.startswith("/api/candidaturas/") and p.endswith("/estado"):
                n = int(self.headers.get("Content-Length") or 0)
                if n > candidaturas.MAX_CORPO:
                    self.send_error(413, "Corpo demasiado grande")
                    return
                try:
                    dados = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                except ValueError:
                    self.send_error(400, "JSON inválido")
                    return
                cid = p[len("/api/candidaturas/"):-len("/estado")].strip("/")
                novo = candidaturas.definir_estado(cid, dados.get("estado") if isinstance(dados, dict) else None)
                if novo is None:
                    self.send_error(400, "Candidatura ou estado inválido")
                else:
                    self._json({"ok": True, "estado": novo})
                return
            self.send_error(404, "Rota não encontrada")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *a):
        pass


def iniciar():
    """Serve a cara em http://127.0.0.1:8765 (só neste PC)."""
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORTA), partial(_H, directory=str(RAIZ)))
    except OSError as e:
        print(f"[Cara aviso] Não consegui abrir a porta {PORTA}: {e}")
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[Cara] abre http://127.0.0.1:{PORTA}  (acrescenta ?debug=1 ao endereço para o painel de testes)")
