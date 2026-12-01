"""Leitura do tnsnames.ora: lista as conexões (alias = descrição) do arquivo."""

import os
import re
from pathlib import Path


def ler_tnsnames(texto: str) -> dict[str, str]:
    """Devolve {ALIAS: descrição em uma linha}. Aceita comentários (#) e 'A, B = (...)'."""
    limpo = "\n".join(l.split("#", 1)[0] for l in texto.splitlines())
    conexoes: dict[str, str] = {}
    i = 0
    while True:
        m = re.compile(r"([A-Za-z0-9_.\-]+(?:\s*,\s*[A-Za-z0-9_.\-]+)*)\s*=\s*\(").search(limpo, i)
        if not m:
            break
        inicio = m.end() - 1
        nivel, j = 0, inicio
        while j < len(limpo):
            if limpo[j] == "(":
                nivel += 1
            elif limpo[j] == ")":
                nivel -= 1
                if nivel == 0:
                    break
            j += 1
        descricao = re.sub(r"\s+", "", limpo[inicio : j + 1])
        for alias in m.group(1).split(","):
            conexoes[alias.strip().upper()] = descricao
        i = j + 1
    return conexoes


def resumo(descricao: str) -> str:
    """'10.0.0.10:1521/servico' para mostrar na lista de escolha."""
    host = re.search(r"\(HOST=([^)]+)\)", descricao, re.I)
    porta = re.search(r"\(PORT=([^)]+)\)", descricao, re.I)
    servico = re.search(r"\((?:SERVICE_NAME|SID)=([^)]+)\)", descricao, re.I)
    partes = [host.group(1) if host else "?", porta.group(1) if porta else "1521", servico.group(1) if servico else "?"]
    return f"{partes[0]}:{partes[1]}/{partes[2]}"


def procurar_tnsnames() -> list[Path]:
    """Lugares comuns do tnsnames.ora no Windows (TNS_ADMIN, ORACLE_HOME, pastas de instalação)."""
    candidatos: list[Path] = []
    for variavel in ("TNS_ADMIN",):
        if os.environ.get(variavel):
            candidatos.append(Path(os.environ[variavel]) / "tnsnames.ora")
    if os.environ.get("ORACLE_HOME"):
        candidatos.append(Path(os.environ["ORACLE_HOME"]) / "network" / "admin" / "tnsnames.ora")
    for raiz in (Path("C:/oracle"), Path("C:/app"), Path("C:/instantclient"), Path("C:/Oracle")):
        if raiz.is_dir():
            candidatos.extend(raiz.glob("**/network/admin/tnsnames.ora"))
            candidatos.extend(raiz.glob("**/tnsnames.ora"))
    vistos, achados = set(), []
    for c in candidatos:
        try:
            chave = c.resolve()
        except OSError:
            continue
        if chave not in vistos and c.is_file() and "sample" not in str(c).lower():
            vistos.add(chave)
            achados.append(c)
    return achados
