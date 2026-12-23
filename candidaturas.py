"""Candidaturas: leitura/escrita local em candidaturas/<id>/ (fora do Git).

Estado: as rotas já existiam no main (semi-feitas, sem validação). Aqui ficaram
reparadas: validação do id (sem path traversal), tamanho máximo do corpo,
estados permitidos e verificação de origem no POST.
Pendente (stub): ingestão/"catch" de vagas e rascunhos de e-mail (fase 3 / fase 1).
"""
import json
import re
from pathlib import Path

DIR = Path(__file__).parent / "candidaturas"
HTML = Path(__file__).parent / "candidaturas.html"
_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ESTADO = re.compile(r"^[a-z0-9_]{1,40}$")
MAX_CORPO = 4096


def _pasta(cid: str):
    """Pasta da candidatura, ou None se o id for inválido/fora de DIR."""
    if not _ID.match(cid or ""):
        return None
    p = (DIR / cid).resolve()
    if p.parent != DIR.resolve() or not p.is_dir():
        return None
    return p


def listar() -> list:
    out = []
    if not DIR.exists():
        return out
    for pasta in sorted(DIR.iterdir()):
        mp = pasta / "meta.json"
        if not pasta.is_dir() or not mp.exists():
            continue
        try:
            meta = json.loads(mp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue  # meta.json estragado não deve deitar a lista abaixo
        ep, cp = pasta / "email_rascunho.txt", pasta / "cv_preview.html"
        meta["email_texto"] = ep.read_text(encoding="utf-8") if ep.exists() else ""
        meta["tem_cv"] = cp.exists()
        out.append(meta)
    return out


def cv_html(cid: str):
    p = _pasta(cid)
    cp = p / "cv_preview.html" if p else None
    return cp.read_bytes() if cp and cp.exists() else None


def definir_estado(cid: str, estado):
    """Devolve o estado novo, ou None se id/estado forem inválidos."""
    p = _pasta(cid)
    if not p or not isinstance(estado, str) or not _ESTADO.match(estado):
        return None
    mp = p / "meta.json"
    if not mp.exists():
        return None
    meta = json.loads(mp.read_text(encoding="utf-8"))
    meta["estado"] = estado
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return estado
