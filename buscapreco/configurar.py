"""Configuração inicial: escolhe o banco (importando um tnsnames.ora ou digitando), pede usuário e
senha de leitura, testa a conexão na hora e grava o .env.

Uso:
    python -m buscapreco.configurar
    python -m buscapreco.configurar --tns "C:\\oracle\\network\\admin\\tnsnames.ora"
"""

import argparse
import getpass
from pathlib import Path

from . import config
from .tns import ler_tnsnames, procurar_tnsnames, resumo

CHAVES = ["ORACLE_CLIENT", "FONTE", "FILIAL", "CODCLI_CONSUMIDOR", "NUMREGIAO", "PORTA",
          "ORACLE_DSN", "ORACLE_HOST", "ORACLE_PORTA", "ORACLE_SERVICO",
          "ORACLE_USUARIO", "ORACLE_SENHA", "ORACLE_ESQUEMA"]


def perguntar(texto: str, padrao: str = "") -> str:
    resposta = input(f"{texto}{f' [{padrao}]' if padrao else ''}: ").strip().strip('"')
    return resposta or padrao


def escolher(titulo: str, opcoes: list[str]) -> int:
    print(f"\n{titulo}")
    for n, opcao in enumerate(opcoes, 1):
        print(f"  {n}. {opcao}")
    while True:
        r = input("Número: ").strip()
        if r.isdigit() and 1 <= int(r) <= len(opcoes):
            return int(r) - 1
        print("Digite um dos números da lista.")


def escolher_banco(caminho_tns: str | None) -> tuple[str, str]:
    """Devolve (descrição para conectar, texto para mostrar)."""
    if not caminho_tns:
        achados = procurar_tnsnames()
        opcoes = [f"Importar {p}" for p in achados] + ["Importar outro tnsnames.ora", "Digitar servidor, porta e serviço"]
        i = escolher("De onde vem a conexão com o banco do WinThor?", opcoes)
        if i < len(achados):
            caminho_tns = str(achados[i])
        elif i == len(achados):
            caminho_tns = perguntar("Caminho do tnsnames.ora (pode arrastar o arquivo para cá)")
        else:
            host = perguntar("Servidor (IP ou nome)")
            porta = perguntar("Porta", "1521")
            servico = perguntar("Serviço (SERVICE_NAME)")
            return f"{host}:{porta}/{servico}", f"{host}:{porta}/{servico}"

    conexoes = ler_tnsnames(Path(caminho_tns).read_text(encoding="latin-1"))
    if not conexoes:
        raise SystemExit(f"Nenhuma conexão encontrada em {caminho_tns}.")
    nomes = sorted(conexoes)
    if len(nomes) == 1:
        alias = nomes[0]
        print(f"Conexão encontrada: {alias} ({resumo(conexoes[alias])})")
    else:
        alias = nomes[escolher("Qual conexão usar?", [f"{n}  ({resumo(conexoes[n])})" for n in nomes])]
    return conexoes[alias], f"{alias} ({resumo(conexoes[alias])})"


def testar(dsn: str, usuario: str, senha: str, esquema: str) -> str:
    """Conecta, confere que enxerga as tabelas do WinThor e devolve o dono delas."""
    from .oracle import iniciar

    oracledb, modo = iniciar()
    print(f"(Oracle em modo {modo})")
    with oracledb.connect(user=usuario, password=senha, dsn=dsn) as conexao:
        cursor = conexao.cursor()
        cursor.execute(
            "SELECT OWNER FROM ALL_TABLES WHERE TABLE_NAME = 'PCEMBALAGEM' "
            "ORDER BY CASE WHEN OWNER = :e THEN 0 WHEN OWNER = USER THEN 1 ELSE 2 END",
            e=(esquema or "").upper(),
        )
        linha = cursor.fetchone()
        if not linha:
            raise RuntimeError("o usuário conecta, mas não enxerga as tabelas do WinThor (PCEMBALAGEM)")
        dono = linha[0]
        cursor.execute(f'SELECT COUNT(*) FROM "{dono}".PCEMBALAGEM WHERE ROWNUM = 1')
        cursor.fetchone()
        return dono


def gravar_env(valores: dict[str, str]) -> Path:
    destino = config.RAIZ / ".env"
    linhas = ["# Gerado por python -m buscapreco.configurar. Não vai para o Git."]
    linhas += [f"{k}={valores.get(k, '')}" for k in CHAVES]
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return destino


def main():
    p = argparse.ArgumentParser(description="Configura a conexão com o banco do WinThor")
    p.add_argument("--tns", help="caminho do tnsnames.ora a importar")
    args = p.parse_args()

    config.carregar_env()
    print("Configuração do BuscaPreco\n")
    dsn, mostrar = escolher_banco(args.tns)

    while True:
        usuario = perguntar("\nUsuário de leitura do banco", config.ler("ORACLE_USUARIO", ""))
        senha = getpass.getpass("Senha (não aparece ao digitar): ")
        esquema = perguntar("Dono das tabelas do WinThor (vazio = descobrir)", config.ler("ORACLE_ESQUEMA", ""))
        print(f"Testando {usuario}@{mostrar}...")
        try:
            dono = testar(dsn, usuario, senha, esquema)
            print(f"Conexão OK. Tabelas do WinThor no esquema {dono}.")
            break
        except Exception as erro:
            from .oracle import explicar
            print(f"Não conectou: {explicar(erro)}")
            if perguntar("Tentar de novo? (s/n)", "s").lower() != "s":
                raise SystemExit("Configuração cancelada; nada foi gravado.")

    valores = {k: config.ler(k, "") for k in CHAVES}
    valores.update(
        FONTE="winthor",
        ORACLE_DSN=dsn, ORACLE_HOST="", ORACLE_PORTA="", ORACLE_SERVICO="",
        ORACLE_USUARIO=usuario, ORACLE_SENHA=senha,
        ORACLE_ESQUEMA="" if dono.upper() == usuario.upper() else dono,
    )
    valores["FILIAL"] = perguntar("Filial da loja (código no WinThor)", valores.get("FILIAL") or "1")
    valores["PORTA"] = perguntar("Porta para os terminais", valores.get("PORTA") or "6500")
    print(f"\nConfiguração gravada em {gravar_env(valores)}.")


if __name__ == "__main__":
    main()
