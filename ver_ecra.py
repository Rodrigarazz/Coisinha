import os
import time
from dotenv import load_dotenv
from google import genai
from mss import MSS
from PIL import Image

load_dotenv()
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-3.5-flash-lite"


def ver_ecra(foco: str = "a pergunta ou erro principal visível", atraso_s: int = 0) -> str:
    if atraso_s > 0:
        for restante in range(atraso_s, 0, -1):
            print(f"\r[Coisinha] A capturar em {restante}s...", end="", flush=True)
            time.sleep(1)
        print("\r[Coisinha] A capturar agora!      ")

    t0 = time.perf_counter()
    with MSS() as sct:
        shot = sct.grab(sct.monitors[1])
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    return analisar(img, foco, t0)


def analisar(img, foco: str, t0: float | None = None, mostrar: bool = True) -> str:
    """Manda uma imagem ao Gemini e devolve a resposta curta (usado pelo PC local e pelo remoto)."""
    t0 = t0 or time.perf_counter()
    img.thumbnail((1280, 720))

    prompt = (
        f"Foca-te EXCLUSIVAMENTE em: {foco}. "
        "Ignora menus, barras, relógios e histórico antigo. "
        "Responde de forma curta e direta ao problema/pergunta visível."
    )

    partes = []
    for chunk in client.models.generate_content_stream(
        model=MODEL,
        contents=[img, prompt],
    ):
        if chunk.text:
            if mostrar:
                print(chunk.text, end="", flush=True)
            partes.append(chunk.text)

    texto = "".join(partes).strip()
    if mostrar:
        print(f"\n[Coisinha] {time.perf_counter() - t0:.1f}s")
    return texto