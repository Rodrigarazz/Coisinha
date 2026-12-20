"""Estado da cara da Coisinha. Uso: iniciar(); set_face("pensa"); falar(texto)."""
import json
from typing import TypedDict
import threading
import time
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).parent / "cara"
PORTA = 8765
CANDIDATURAS_DIR = Path(__file__).parent / "candidaturas"
CANDIDATURAS_HTML = Path(__file__).parent / "candidaturas.html"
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
_look = {"roupa": [], "ambiente": ""}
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
    """Executa VÁRIAS FASES NO TEMPO, cada uma com a sua expressão, roupa e ambiente.
    Usa SÓ esta ferramenta (e não mudar_cara, vestir ou mudar_ambiente) quando o pedido tiver
    fases sucessivas ("depois", "a seguir", "e no fim"). Um passo por fase, pela ordem pedida.
    Num passo, roupa e ambiente só mudam se os indicares; o que não indicares fica como estava.

    Args:
        passos: lista de fases (máx. 12). Cada fase tem:
            estado: expressão (normal, ouvir, pensa, ver, foco, erro, feito, dormir, musica, alerta,
                confuso, falar, sorriso, oculos, orgulho, bocejo, pisca, surpresa, preocupado, fechado);
            roupa: lista com gorro, oculos_professor, oculos_sol ([] tira tudo);
            ambiente: chuva, neve, sol, noite ("" tira o ambiente);
            segundos: duração da fase (0.5 a 30, por defeito 3).
        manter_ultimo: True se no fim a última expressão deve ficar (em vez de voltar ao normal).

    Returns:
        Texto a confirmar o que vai acontecer, ou o erro.
    """
    r = _tocar(list(passos or []), bool(manter_ultimo))
    _reg(f"sequencia({passos}, manter_ultimo={manter_ultimo}) -> {r}")
    return r


def _tocar(passos: list, manter_ultimo: bool) -> str:
    global _bloqueio_ate, _seq_id
    if not passos or len(passos) > 12:
        return "Erro: indica entre 1 e 12 passos."
    limpos = []
    for p in passos:
        e = str(p.get("estado") or "normal").strip().lower()
        if e not in EXPRESSOES:
            return f"Erro: expressão inválida {e!r}. Válidas: {', '.join(EXPRESSOES)}"
        item = {"estado": e, "segundos": min(30.0, max(0.5, float(p.get("segundos") or 3.0)))}
        if "roupa" in p and p["roupa"] is not None:
            r = [p["roupa"]] if isinstance(p["roupa"], str) else list(p["roupa"])
            r = [str(x).strip().lower() for x in r]
            if any(x not in ROUPAS for x in r):
                return f"Erro: roupa inválida {r}. Válidas: {', '.join(ROUPAS)}"
            item["roupa"] = r
        if "ambiente" in p and p["ambiente"] is not None:
            amb = str(p["ambiente"]).strip().lower()
            if amb and amb not in AMBIENTES:
                return f"Erro: ambiente inválido {amb!r}. Válidos: {', '.join(AMBIENTES)}"
            item["ambiente"] = amb
        limpos.append(item)
    _seq_id += 1
    meu_id = _seq_id
    _bloqueio_ate = time.time() + sum(i["segundos"] for i in limpos) + 0.5

    def _correr():
        global _bloqueio_ate
        for k, it in enumerate(limpos):
            if _seq_id != meu_id:
                return
            ultimo = manter_ultimo and k == len(limpos) - 1
            set_face(it["estado"], 0.0 if ultimo else it["segundos"], _forcar=True)
            if "roupa" in it or "ambiente" in it:
                set_look(it.get("roupa"), it.get("ambiente"))
            time.sleep(it["segundos"])
        if _seq_id == meu_id:
            _bloqueio_ate = 0.0
            if not manter_ultimo:
                set_face("normal", _forcar=True)

    threading.Thread(target=_correr, daemon=True).start()
    return f"A executar {len(limpos)} passos: " + " > ".join(i["estado"] for i in limpos) + "."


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


class _H(SimpleHTTPRequestHandler):
    def do_GET(self):
       if self.path == "/candidaturas":
            if not CANDIDATURAS_HTML.exists():
                self.send_error(404, "candidaturas.html não encontrado")
                return
            data = CANDIDATURAS_HTML.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path == "/api/candidaturas":
            resultado = []
            if CANDIDATURAS_DIR.exists():
                for pasta in sorted(CANDIDATURAS_DIR.iterdir()):
                    meta_path = pasta / "meta.json"
                    if not pasta.is_dir() or not meta_path.exists():
                        continue
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    email_path = pasta / "email_rascunho.txt"
                    cv_path = pasta / "cv_preview.html"
                    meta["email_texto"] = email_path.read_text(encoding="utf-8") if email_path.exists() else ""
                    meta["tem_cv"] = cv_path.exists()
                    resultado.append(meta)
            data = json.dumps(resultado, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if self.path.startswith("/api/candidaturas/") and self.path.endswith("/cv"):
            cid = self.path[len("/api/candidaturas/"):-len("/cv")].strip("/")
            cv_path = CANDIDATURAS_DIR / cid / "cv_preview.html"
            if not cv_path.exists():
                self.send_error(404, "CV não encontrado")
                return
            data = cv_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
    def do_POST(self):
        if self.path.startswith("/api/candidaturas/") and self.path.endswith("/estado"):
            cid = self.path[len("/api/candidaturas/"):-len("/estado")].strip("/")
            meta_path = CANDIDATURAS_DIR / cid / "meta.json"
            if not meta_path.exists():
                self.send_error(404, "Candidatura não encontrada")
                return
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length else b"{}"
            dados = json.loads(body.decode("utf-8"))
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            meta["estado"] = dados.get("estado", meta.get("estado", "pendente_revisao"))
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            resp = json.dumps({"ok": True, "estado": meta["estado"]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)
            return
        self.send_error(404, "Rota não encontrada")


def iniciar():
    """Serve a cara em http://127.0.0.1:8765 (só neste PC)."""
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORTA), partial(_H, directory=str(RAIZ)))
    except OSError as e:
        print(f"[Cara aviso] Não consegui abrir a porta {PORTA}: {e}")
        return
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"[Cara] abre http://127.0.0.1:{PORTA}  (tecla D = botões de teste)")
