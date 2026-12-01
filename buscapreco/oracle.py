"""Conexão com o Oracle sem depender do Oracle instalado no cliente.

- Com a pasta instantclient/ ao lado do programa (ou ORACLE_CLIENT no .env): usa esse Instant Client (modo thick).
  Necessário quando o banco só aceita a senha no padrão antigo (DPY-3015) ou é anterior ao Oracle 12.1.
- Sem ela: modo thin, Python puro.
"""

import sys
from pathlib import Path

from . import config

_iniciado = False


def pasta_instantclient() -> Path | None:
    informada = config.ler("ORACLE_CLIENT")
    candidatos = [Path(informada)] if informada else []
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else config.RAIZ
    candidatos.append(base / "instantclient")
    for pasta in candidatos:
        if (pasta / "oci.dll").is_file() or (pasta / "libclntsh.so").is_file():
            return pasta
    return None


def _isolar_de_outros_oracle(pasta: Path) -> None:
    """Garante que o oci.dll carregado é o da nossa pasta, mesmo com outro Oracle Client no computador.

    Lojas com WinThor costumam ter um Oracle Client antigo (ex.: 10.2) no PATH. No programa empacotado o Windows
    achava o oci.dll de lá primeiro (erro DPI-1072: versão não suportada). Por isso: tira do PATH deste processo as
    pastas de outros Oracle, põe a nossa na frente e carrega o oci.dll pelo caminho completo (o Windows reaproveita
    a DLL já carregada quando alguém pede "oci.dll" pelo nome)."""
    import ctypes
    import os

    outros = [p for p in os.environ.get("PATH", "").split(os.pathsep)
              if p and (Path(p) / "oci.dll").is_file() and Path(p).resolve() != pasta.resolve()]
    os.environ["PATH"] = os.pathsep.join([str(pasta)] + [p for p in os.environ.get("PATH", "").split(os.pathsep)
                                                         if p and p not in outros])
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(str(pasta))
    if sys.platform == "win32":
        ctypes.WinDLL(str(pasta / "oci.dll"))


def iniciar():
    """Escolhe o modo uma vez, antes da primeira conexão. Devolve 'thick (pasta)' ou 'thin'."""
    global _iniciado
    import oracledb

    pasta = pasta_instantclient()
    if not _iniciado:
        if pasta:
            _isolar_de_outros_oracle(pasta)
            oracledb.init_oracle_client(lib_dir=str(pasta))
        _iniciado = True
    return oracledb, (f"thick ({pasta})" if pasta else "thin")


def diagnostico() -> str:
    """Pasta e versão do Oracle Client realmente carregado (BuscaPreco.exe --diagnostico-oracle arquivo)."""
    oracledb, modo = iniciar()
    versao = ".".join(map(str, oracledb.clientversion())) if not oracledb.is_thin_mode() else "-"
    return f"modo {modo}; Oracle Client {versao}"


def explicar(erro: Exception) -> str:
    texto = str(erro)
    if "DPY-3015" in texto or "DPY-3010" in texto:
        return (texto + "\n  O banco usa senha no padrão antigo ou é anterior ao Oracle 12.1: falta o Instant Client"
                " na pasta instantclient (python ferramentas/baixar_instantclient.py).")
    return texto
