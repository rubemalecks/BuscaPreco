"""Configuração do programa.

Ordem (a primeira que tiver o valor ganha):
1. variável de ambiente;
2. config.dat, criptografado com a chave desta máquina (gravado pelo assistente de configuração);
3. arquivo .env (só para desenvolvimento; não guarde senha nele em produção).
"""

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def carregar_env() -> None:
    from . import cofre

    try:
        for chave, valor in cofre.ler().items():
            if valor not in (None, ""):
                os.environ.setdefault(chave, str(valor))
    except OSError as erro:
        raise SystemExit(f"Configuração criptografada ilegível: {erro}. Rode o assistente de configuração de novo.")

    for pasta in (Path.cwd(), RAIZ):
        arquivo = pasta / ".env"
        if arquivo.is_file():
            for linha in arquivo.read_text(encoding="utf-8").splitlines():
                linha = linha.strip()
                if not linha or linha.startswith("#") or "=" not in linha:
                    continue
                chave, valor = linha.split("=", 1)
                valor = valor.strip()
                if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
                    valor = valor[1:-1]
                if valor:
                    os.environ.setdefault(chave.strip(), valor)
            return


def ler(chave: str, padrao: str | None = None) -> str | None:
    valor = os.environ.get(chave, "").strip()
    return valor or padrao


def obrigatorio(chave: str) -> str:
    valor = ler(chave)
    if not valor:
        raise SystemExit(f"Falta {chave} na configuração: rode o assistente de configuração.")
    return valor
