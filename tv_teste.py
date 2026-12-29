"""Testar teclas da TV à mão. Escreve uma ação (ok, enter, home, voltar, desligar, direita...) ou 'sair'."""
import tv

while True:
    a = input("tecla> ").strip()
    if a in ("sair", ""):
        break
    print(tv.executar(*(a.split(" ", 1) + [""])[:2]))
