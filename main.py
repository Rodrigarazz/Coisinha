import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise RuntimeError("Falta a GEMINI_API_KEY no ficheiro .env")

regras_path = Path(__file__).parent / "regras.md"
regras = regras_path.read_text(encoding="utf-8") if regras_path.exists() else ""

client = genai.Client(api_key=api_key)

pergunta = input("Tu: ").strip()
if pergunta:
    resposta = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=pergunta,
        config={"system_instruction": regras},
    )
    print(f"\nCoisinha: {resposta.text}")