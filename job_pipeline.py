"""Pipeline de candidaturas: filtra vagas contra o CV e prepara CV + e-mail em rascunho.

Estado: protótipo do Rodrigo (já fazia filtro, score, e-mail e CV em HTML), reaproveitado.
Reparado: HTML escapado (vagas vindas de fora não injetam código), ids validados
(sem path traversal), e-mail sem factos escritos à mão (só o que está no cv_master.json),
ligação ao Telegram via emails.py. Pendente (stub): recolha automática de vagas
(VAGAS_TESTE são fixtures) e PDF do CV. cv_master.json e candidaturas/ ficam fora do Git.
"""
import html
import json
import re
from pathlib import Path

BASE = Path(__file__).parent
CV_PATH = BASE / "cv_master.json"
FILTROS_PATH = BASE / "filtros.json"
OUT_DIR = BASE / "candidaturas"

# Vagas de teste (substitui depois por fixtures ou leitura de páginas reais)
VAGAS_TESTE = [
    {
        "id": "robotech_lisboa",
        "empresa": "RoboTech Lisboa",
        "cargo": "Técnico de Robótica e Eletrónica",
        "localizacao": "Lisboa",
        "url": "https://exemplo.pt/vagas/robotech-lisboa",
        "email_contacto": "rh@robotech-exemplo.pt",
        "requisitos": ["PCB", "Eagle", "ESP32", "soldadura", "robótica", "testes"],
    },
    {
        "id": "autoind_oeiras",
        "empresa": "AutoInd Oeiras",
        "cargo": "Técnico de Automação e Sistemas",
        "localizacao": "Área Metropolitana de Lisboa",
        "url": "https://exemplo.pt/vagas/autoind-oeiras",
        "email_contacto": "carreiras@autoind-exemplo.pt",
        "requisitos": ["automação", "PLC", "Python", "Linux", "redes"],
    },
    {
        "id": "mech_porto",
        "empresa": "MechNorte",
        "cargo": "Técnico de Manutenção",
        "localizacao": "Porto",
        "url": "https://exemplo.pt/vagas/mechnorte",
        "email_contacto": "jobs@mechnorte-exemplo.pt",
        "requisitos": ["automação", "eletrónica"],
    },
]


_ID = re.compile(r"^[a-z0-9_-]{1,64}$")


def carregar_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _esc(obj):
    """Escapa todas as strings (HTML) de uma estrutura, para o CV nunca executar código das vagas."""
    if isinstance(obj, str):
        return html.escape(obj)
    if isinstance(obj, list):
        return [_esc(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _esc(v) for k, v in obj.items()}
    return obj


def normalizar(txt: str) -> str:
    return re.sub(r"\s+", " ", txt.strip().lower())


def avaliar_vaga(vaga: dict, cv: dict, filtros: dict) -> tuple[bool, int, str, list[str]]:
    loc_vaga = normalizar(vaga["localizacao"])
    loc_aceites = [normalizar(l) for l in filtros["localizacoes_aceites"]]
    if not any(loc in loc_vaga for loc in loc_aceites):
        return False, 0, f"Fora da localização aceite ({vaga['localizacao']})", []

    texto_cv = normalizar(json.dumps(cv, ensure_ascii=False))
    matches = [req for req in vaga["requisitos"] if normalizar(req) in texto_cv]

    score = int((len(matches) / max(len(vaga["requisitos"]), 1)) * 100)
    if score < filtros["score_minimo"]:
        return False, score, f"Score abaixo do mínimo ({score} < {filtros['score_minimo']})", matches

    return True, score, "Aprovada pelo filtro inicial", matches


def gerar_email(vaga: dict, cv: dict, matches: list[str]) -> str:
    ident = cv["identidade"]
    nome = ident["nome"]
    destaque = ", ".join(matches[:4]) if matches else "as áreas desta função"
    req = {normalizar(r) for r in vaga["requisitos"]}
    exps = sorted(cv.get("experiencias", []),
                  key=lambda e: sum(1 for t in e.get("tags", []) if normalizar(t) in req), reverse=True)
    # só factos que estão no CV (proibir_invencao_cv)
    frases = []
    if exps:
        frases.append(f"Tenho experiência como {exps[0]['cargo']} na {exps[0]['empresa']}")
    if cv.get("educacao"):
        frases.append(f"estou a formar-me em {cv['educacao'][0]['curso']}")
    apres = (" e ".join(frases) + f", com foco direto em {destaque}.") if frases else f"Tenho foco direto em {destaque}."
    return (
        f"Assunto: Candidatura — {vaga['cargo']} | {nome}\n\n"
        f"Olá equipa da {vaga['empresa']},\n\n"
        f"Vi a oportunidade para {vaga['cargo']} ({vaga['localizacao']}) e gostaria de me candidatar. "
        f"{apres}\n\n"
        f"Em anexo segue o meu CV. Fico disponível para conversarmos.\n\n"
        f"Com os melhores cumprimentos,\n"
        f"{nome}\n"
        f"{ident['email']} | {ident['telefone']}\n"
        f"{ident['linkedin']}\n"
    )


def gerar_cv_html(vaga: dict, cv: dict, matches: list[str]) -> str:
    vaga, cv = _esc(vaga), _esc(cv)
    ident = cv["identidade"]
    req_norm = {normalizar(r) for r in vaga["requisitos"]}

    exps = sorted(
        cv["experiencias"],
        key=lambda e: sum(1 for t in e.get("tags", []) if normalizar(t) in req_norm),
        reverse=True,
    )

    blocos_exp = ""
    for e in exps:
        itens = "".join(f"<li>{d}</li>" for d in e.get("destaques", []))
        blocos_exp += f"""
        <div class="item">
          <div class="item-head">
            <span class="item-title">{e['cargo']} — {e['empresa']}</span>
            <span class="item-date">{e['periodo']}</span>
          </div>
          <ul>{itens}</ul>
        </div>"""

    blocos_edu = ""
    for ed in cv.get("educacao", []):
        itens_ed = "".join(f"<li>{d}</li>" for d in ed.get("detalhes", []))
        ul_ed = f"<ul>{itens_ed}</ul>" if itens_ed else ""
        blocos_edu += f"""
        <div class="item">
          <div class="item-head">
            <span class="item-title">{ed['instituicao']}</span>
            <span class="item-date">{ed['periodo']}</span>
          </div>
          <div class="item-sub"><strong>{ed['curso']}</strong></div>
          {ul_ed}
        </div>"""

    projetos = cv.get("projetos", [])
    secao_projetos = ""
    if projetos:
        itens_proj = ""
        for p in projetos:
            itens_p = "".join(f"<li>{d}</li>" for d in p.get("destaques", []))
            ul_p = f"<ul>{itens_p}</ul>" if itens_p else ""
            resumo = f'<p class="texto">{p["resumo"]}</p>' if p.get("resumo") else ""
            itens_proj += f"""
            <div class="item">
              <div class="item-title">{p['nome']}</div>
              {resumo}
              {ul_p}
            </div>"""
        secao_projetos = f"""
        <section>
          <h2>Projetos</h2>
          {itens_proj}
        </section>"""

    labels_comp = {
        "eletronica_hardware": "Eletrónica & Hardware",
        "cad_3d": "Modelação & 3D",
        "linguagens": "Linguagens & Frameworks",
        "redes_sistemas": "Redes & Sistemas",
    }
    linhas_comp = ""
    for chave, valor in cv.get("competencias", {}).items():
        titulo = labels_comp.get(chave, chave)
        texto = ", ".join(valor) if isinstance(valor, list) else str(valor)
        linhas_comp += f'<p class="texto"><strong>{titulo}:</strong> {texto}</p>'

    idiomas_txt = ", ".join(
        f"{i['idioma']} — {i['nivel']}" for i in ident.get("idiomas", [])
    )
    if idiomas_txt:
        linhas_comp += f'<p class="texto"><strong>Idiomas:</strong> {idiomas_txt}</p>'

    return f"""<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="utf-8">
<title>CV {ident['nome']} - {vaga['empresa']}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", Arial, sans-serif;
    background: #eef1f5;
    margin: 0;
    padding: 24px 12px;
    color: #1f2937;
    line-height: 1.45;
  }}
  .page {{
    max-width: 820px;
    margin: 0 auto;
    background: #ffffff;
    padding: 32px 36px;
    border-radius: 6px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.08);
  }}
  header {{
    border-bottom: 2px solid #14213d;
    padding-bottom: 14px;
    margin-bottom: 18px;
  }}
  h1 {{
    margin: 0 0 6px 0;
    font-size: 26px;
    color: #14213d;
  }}
  .contacts {{
    font-size: 12.5px;
    color: #374151;
  }}
  .contacts a {{
    color: #1d4ed8;
    text-decoration: none;
  }}
  section {{
    margin-bottom: 18px;
  }}
  h2 {{
    font-size: 12.5px;
    text-transform: uppercase;
    letter-spacing: 0.9px;
    color: #14213d;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 3px;
    margin: 0 0 10px 0;
  }}
  .item {{
    margin-bottom: 11px;
    break-inside: avoid;
  }}
  .item-head {{
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }}
  .item-title {{
    font-weight: 700;
    font-size: 13px;
    color: #111827;
  }}
  .item-date {{
    font-size: 12px;
    color: #6b7280;
    white-space: nowrap;
  }}
  .item-sub {{
    font-size: 12.5px;
    color: #4b5563;
  }}
  ul {{
    margin: 4px 0 0 18px;
    padding: 0;
    font-size: 12.5px;
  }}
  li {{
    margin-bottom: 3px;
  }}
  .texto {{
    margin: 4px 0;
    font-size: 12.5px;
    color: #374151;
  }}
  @media print {{
    body {{ background: #ffffff; padding: 0; }}
    .page {{ box-shadow: none; border-radius: 0; padding: 18px 24px; max-width: 100%; }}
  }}
</style>
</head>
<body>
  <div class="page">
    <header>
      <h1>{ident['nome']}</h1>
      <div class="contacts">
        {ident['email']} | {ident['telefone']} | {ident['localizacao']} |
        <a href="{ident['linkedin']}">LinkedIn</a> |
        <a href="{ident['github']}">GitHub</a>
      </div>
    </header>

    <section>
      <h2>Resumo Profissional</h2>
      <p class="texto">{cv['resumo_base']}</p>
    </section>

    <section>
      <h2>Experiência Profissional</h2>
      {blocos_exp}
    </section>

    {secao_projetos}

    <section>
      <h2>Educação</h2>
      {blocos_edu}
    </section>

    <section>
      <h2>Competências Técnicas &amp; Idiomas</h2>
      {linhas_comp}
    </section>
  </div>
</body>
</html>
"""


def main():
    if not CV_PATH.exists():
        raise SystemExit("Falta o cv_master.json (os teus dados, fora do Git).")
    cv = carregar_json(CV_PATH)
    filtros = carregar_json(FILTROS_PATH)
    OUT_DIR.mkdir(exist_ok=True)

    for vaga in VAGAS_TESTE:
        if not _ID.match(str(vaga.get("id", ""))):
            print(f"[SKIP] id de vaga inválido: {str(vaga.get('id'))[:30]!r}")
            continue
        passou, score, motivo, matches = avaliar_vaga(vaga, cv, filtros)
        pasta = OUT_DIR / vaga["id"]
        pasta.mkdir(exist_ok=True)

        meta = {
            "id": vaga["id"],
            "empresa": vaga["empresa"],
            "cargo": vaga["cargo"],
            "localizacao": vaga["localizacao"],
            "url": vaga["url"],
            "email_contacto": vaga["email_contacto"],
            "score": score,
            "aprovada_filtro": passou,
            "estado": "pendente_revisao" if passou else "rejeitada_filtro",
            "motivo_filtro": motivo,
            "matches_cv": matches,
        }
        (pasta / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        if passou:
            (pasta / "email_rascunho.txt").write_text(gerar_email(vaga, cv, matches), encoding="utf-8")
            (pasta / "cv_preview.html").write_text(gerar_cv_html(vaga, cv, matches), encoding="utf-8")
            print(f"[OK] {vaga['empresa']} | score={score}% | gerado em {pasta}")
        else:
            print(f"[SKIP] {vaga['empresa']} | {motivo}")


if __name__ == "__main__":
    main()


# ---- Ferramentas do Gemini ----
def listar_candidaturas() -> str:
    """Lista as candidaturas preparadas, com empresa, cargo, score e estado."""
    import candidaturas
    v = candidaturas.listar()
    if not v:
        return "Não há candidaturas. Corre job_pipeline.py para gerar as de teste."
    return "\n".join(f"{m['id']}: {m.get('empresa')} – {m.get('cargo')} | score {m.get('score')}% | {m.get('estado')}" for m in v)


def preparar_email_candidatura(id: str) -> str:
    """Cria o rascunho de e-mail de uma candidatura para o utilizador aprovar no Telegram.
    Não envia nada. Lembra o utilizador de anexar o CV ao enviar.

    Args:
        id: identificador da candidatura (ver listar_candidaturas).
    """
    import candidaturas
    import emails
    if not _ID.match(str(id or "")):
        return "Erro: id inválido."
    pasta = candidaturas._pasta(id)
    if not pasta or not (pasta / "email_rascunho.txt").exists():
        return "Erro: candidatura não encontrada ou sem e-mail gerado (foi rejeitada pelo filtro?)."
    meta = json.loads((pasta / "meta.json").read_text(encoding="utf-8"))
    texto = (pasta / "email_rascunho.txt").read_text(encoding="utf-8")
    assunto, _, corpo = texto.partition("\n\n")
    res = emails.rascunhar_email(meta.get("email_contacto", ""), assunto.removeprefix("Assunto:").strip(), corpo)
    if not res.startswith("Erro"):
        candidaturas.definir_estado(id, "rascunho_email")
        res += " Lembra-te de anexar o CV antes de enviar."
    return res
