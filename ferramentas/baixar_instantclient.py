"""Baixa o Oracle Instant Client (Basic Light 19, Windows 64 bits) para a pasta instantclient/ do programa.

Por que: o modo sem Oracle Client do python-oracledb (thin) não conecta em bancos que só aceitam a senha no
padrão antigo (erro DPY-3015, verificador 10G) nem em Oracle anterior ao 12.1. Com o Instant Client na pasta do
programa ele conecta, e o cliente não precisa instalar nada. A versão 19 fala com Oracle 11.2 em diante.

Uso:  python ferramentas/baixar_instantclient.py
O Instant Client é da Oracle, com licença própria (gratuita, permite distribuir junto do programa); não vai para o Git.
"""

import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

URL = ("https://download.oracle.com/otn_software/nt/instantclient/1926000/"
       "instantclient-basiclite-windows.x64-19.26.0.0.0dbru.zip")
DESTINO = Path(__file__).resolve().parent.parent / "instantclient"


def main():
    if (DESTINO / "oci.dll").is_file():
        print(f"Já existe: {DESTINO}")
        return
    print(f"Baixando {URL} ...")
    with urllib.request.urlopen(URL, timeout=120) as resposta:
        dados = resposta.read()
    with zipfile.ZipFile(io.BytesIO(dados)) as z:
        temporario = DESTINO.with_name("instantclient_tmp")
        shutil.rmtree(temporario, ignore_errors=True)
        z.extractall(temporario)
    pasta = next(p.parent for p in temporario.rglob("oci.dll"))
    shutil.move(str(pasta), str(DESTINO))
    shutil.rmtree(temporario, ignore_errors=True)
    print(f"Instant Client em {DESTINO}")


if __name__ == "__main__":
    sys.exit(main())
