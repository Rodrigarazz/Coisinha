"""Ligar o Coisinha à TV por ADB (1 vez). Antes: ativar Depuração por rede/USB nas opções de programador da TV.
Aparece na TV um pedido 'Permitir depuração?' -> marca 'Permitir sempre' e OK."""
import os

from adb_shell.adb_device import AdbDeviceTcp
from adb_shell.auth.keygen import keygen
from adb_shell.auth.sign_pycryptodome import PycryptodomeAuthSigner
from dotenv import load_dotenv

import tv

load_dotenv()
os.makedirs(tv.DADOS, exist_ok=True)
if not os.path.exists(tv.ADB_CHAVE):
    keygen(tv.ADB_CHAVE)
dev = AdbDeviceTcp(tv._ip(), 5555, default_transport_timeout_s=30)
print("A ligar... olha para a TV e aceita o pedido.")
dev.connect(rsa_keys=[PycryptodomeAuthSigner(tv.ADB_CHAVE)], auth_timeout_s=60)
print("Ligado! Modelo:", dev.shell("getprop ro.product.model").strip())
dev.shell("input keyevent KEYCODE_HOME")
print("Enviei HOME. Se a TV foi para o ecrã inicial, está tudo bem. Agora põe TV_ADB=1 no .env.")
dev.close()
