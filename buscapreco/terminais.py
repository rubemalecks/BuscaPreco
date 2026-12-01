"""Terminais cadastrados: cada um com nome, IP e a loja dele (filial, região de preço, consumidor final).

O servidor reconhece o terminal pelo IP de onde ele conecta. Terminal fora da lista usa a loja padrão
(ou é recusado, se ACEITAR_DESCONHECIDOS=N). Guardado na configuração criptografada, na chave TERMINAIS (JSON).
"""

import json
import time
from dataclasses import asdict, dataclass, field

from . import config


@dataclass
class Terminal:
    nome: str
    ip: str
    filial: str = ""          # vazio = filial padrão
    regiao: int | None = None  # vazio = região padrão (ou a da filial)
    codcli: int | None = None  # vazio = consumidor final padrão
    ativo: bool = True

    @staticmethod
    def de_dict(d: dict) -> "Terminal":
        return Terminal(
            nome=str(d.get("nome") or d.get("ip")), ip=str(d["ip"]).strip(), filial=str(d.get("filial") or ""),
            regiao=int(d["regiao"]) if d.get("regiao") not in (None, "") else None,
            codcli=int(d["codcli"]) if d.get("codcli") not in (None, "") else None,
            ativo=bool(d.get("ativo", True)))


def carregar() -> list[Terminal]:
    texto = config.ler("TERMINAIS")
    if not texto:
        return []
    return [Terminal.de_dict(d) for d in json.loads(texto)]


def para_texto(lista: list[Terminal]) -> str:
    return json.dumps([asdict(t) for t in lista], ensure_ascii=False)


@dataclass
class Situacao:
    """O que o servidor sabe de cada terminal agora (gravado em status.json para o assistente mostrar)."""
    nome: str
    ip: str
    conectado: bool = False
    modelo: str = ""
    desde: str = ""
    ultima_consulta: str = ""
    ultimo_resultado: str = ""
    consultas: int = 0
    extras: dict = field(default_factory=dict)


def agora() -> str:
    return time.strftime("%d/%m %H:%M:%S")
