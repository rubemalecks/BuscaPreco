"""Configuração criptografada com a proteção de dados do Windows (DPAPI).

O arquivo config.dat guarda tudo (banco, usuário, senha, filial...) cifrado com a chave desta máquina:
- aberto no Bloco de Notas, é ilegível;
- copiado para outro computador, não abre;
- o servidor (rodando como serviço do Windows) e o assistente conseguem ler, porque a chave é da máquina.

Limite honesto: um programa rodando NESTE computador, com acesso ao arquivo, consegue decifrar. A pasta do
arquivo fica restrita a administradores e ao sistema (ver instalador).
"""

import ctypes
import ctypes.wintypes as wt
import json
import os
import sys
from pathlib import Path

CRYPTPROTECT_UI_FORBIDDEN = 0x1
CRYPTPROTECT_LOCAL_MACHINE = 0x4
# Complemento fixo da chave: impede que outro programa que use DPAPI "por acaso" leia este arquivo.
ENTROPIA = b"BuscaPreco/config/v1"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(dados: bytes) -> _Blob:
    buffer = ctypes.create_string_buffer(dados, len(dados))
    return _Blob(len(dados), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))


def _ler_blob(blob: _Blob) -> bytes:
    dados = ctypes.string_at(blob.pbData, blob.cbData)
    ctypes.windll.kernel32.LocalFree(blob.pbData)
    return dados


def cifrar(dados: bytes) -> bytes:
    entrada, entropia, saida = _blob(dados), _blob(ENTROPIA), _Blob()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(entrada), "BuscaPreco", ctypes.byref(entropia), None, None,
        CRYPTPROTECT_UI_FORBIDDEN | CRYPTPROTECT_LOCAL_MACHINE, ctypes.byref(saida))
    if not ok:
        raise OSError(ctypes.GetLastError(), "não consegui cifrar a configuração")
    return _ler_blob(saida)


def decifrar(dados: bytes) -> bytes:
    entrada, entropia, saida = _blob(dados), _blob(ENTROPIA), _Blob()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(entrada), None, ctypes.byref(entropia), None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(saida))
    if not ok:
        raise OSError(ctypes.GetLastError(), "não consegui abrir a configuração (foi criada em outro computador?)")
    return _ler_blob(saida)


def pasta_dados() -> Path:
    """Programa instalado: C:\\ProgramData\\BuscaPreco. Em desenvolvimento: a pasta do projeto."""
    if getattr(sys, "frozen", False):
        return Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "BuscaPreco"
    return Path(__file__).resolve().parent.parent


def arquivo_config() -> Path:
    return pasta_dados() / "config.dat"


def ler() -> dict[str, str]:
    arquivo = arquivo_config()
    if not arquivo.is_file():
        return {}
    return json.loads(decifrar(arquivo.read_bytes()).decode("utf-8"))


def gravar(valores: dict[str, str]) -> Path:
    arquivo = arquivo_config()
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_bytes(cifrar(json.dumps(valores, ensure_ascii=False).encode("utf-8")))
    temporario.replace(arquivo)
    restringir(arquivo)
    return arquivo


def restringir(arquivo: Path) -> None:
    """Só administradores e o sistema leem o config.dat (a pasta deixa o usuário comum ler log e situação)."""
    if getattr(sys, "frozen", False):
        import subprocess

        subprocess.run(["icacls", str(arquivo), "/inheritance:r", "/grant:r", "*S-1-5-32-544:F", "*S-1-5-18:F"],
                       capture_output=True, creationflags=0x08000000)
