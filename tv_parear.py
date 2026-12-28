"""Emparelhar o Coisinha com a TV (fazer 1 vez). Aparece um código de 6 caracteres na TV."""
import asyncio
import os

from dotenv import load_dotenv

import tv

load_dotenv()


async def main():
    os.makedirs(tv.DADOS, exist_ok=True)
    remote = tv._cliente()
    await remote.async_generate_cert_if_missing()
    await remote.async_start_pairing()
    codigo = input("Escreve o código que está no ecrã da TV: ").strip()
    await remote.async_finish_pairing(codigo)
    print("Emparelhado! Já podes usar: python -c \"import tv; print(tv.executar('estado'))\"")


asyncio.run(main())
