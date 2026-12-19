from pathlib import Path

BASE_DOCS_DIR = Path(__file__).resolve().parent / "docs_teste"
EXTENSOES_PERMITIDAS = {".txt", ".md", ".log", ".csv", ".json"}
MAX_CHARS_POR_FICHEIRO = 8000


def listar_documentos_teste() -> list[str]:
    """Lista os ficheiros disponíveis na pasta docs_teste."""
    if not BASE_DOCS_DIR.exists():
        return []
    return [
        p.name
        for p in sorted(BASE_DOCS_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in EXTENSOES_PERMITIDAS
    ]


def ler_documento_teste(nome_ficheiro: str) -> dict:
    """Lê o conteúdo de um ficheiro específico dentro de docs_teste."""
    if not BASE_DOCS_DIR.exists():
        return {"erro": "Pasta docs_teste não existe."}

    base = BASE_DOCS_DIR.resolve()
    destino = (BASE_DOCS_DIR / nome_ficheiro).resolve()

    if base not in destino.parents or not destino.is_file():
        return {"erro": f"Ficheiro inválido ou fora de docs_teste: {nome_ficheiro}"}

    if destino.suffix.lower() not in EXTENSOES_PERMITIDAS:
        return {"erro": f"Extensão não suportada: {destino.suffix}"}

    conteudo = destino.read_text(encoding="utf-8", errors="replace")
    truncado = len(conteudo) > MAX_CHARS_POR_FICHEIRO
    return {
        "ficheiro": destino.name,
        "truncado": truncado,
        "conteudo": conteudo[:MAX_CHARS_POR_FICHEIRO],
    }


def ler_todos_documentos_teste() -> list[dict]:
    """Lê todos os documentos suportados dentro de docs_teste."""
    return [ler_documento_teste(nome) for nome in listar_documentos_teste()]