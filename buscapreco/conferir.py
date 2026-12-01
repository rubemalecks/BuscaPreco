"""Mostra todos os preços que o WinThor guarda para um código de barras, para comparar com o caixa.

Uso:
    python -m buscapreco.conferir 7891035800214 7891234567890
    python -m buscapreco.conferir --conexao          (só testa a conexão com o banco)

Para cada código mostra a embalagem (preço de venda, oferta e período) e o preço do produto por
região. Compare com o que o PDV cobra: o terminal tem de mostrar o mesmo valor.
"""

import argparse

from . import config
from .fontes import FonteWinthor, conectar_oracle

SQL_EMBALAGEM = """
SELECT e.CODFILIAL, e.CODPROD, p.DESCRICAO, e.DESCRICAOECF, e.EMBALAGEM, e.QTUNIT,
       e.PVENDA, e.POFERTA, e.DTOFERTAINI, e.DTOFERTAFIM, e.PVENDAATAC, e.DTINATIVO, p.DTEXCLUSAO
  FROM PCEMBALAGEM e
  JOIN PCPRODUT p ON p.CODPROD = e.CODPROD
 WHERE e.CODAUXILIAR = :codigo
 ORDER BY e.CODFILIAL
"""

SQL_REGIAO = """
SELECT t.NUMREGIAO, t.PVENDA, t.POFERTA, t.PVENDA1, t.PVENDA2, t.PVENDA3
  FROM PCTABPR t
 WHERE t.CODPROD = :codprod
 ORDER BY t.NUMREGIAO
"""

SQL_CAIXAS = """
SELECT NUMCAIXA, CODFILIAL, NUMREGIAO FROM PCCAIXA ORDER BY NUMCAIXA
"""


def mostrar(cursor, sql, **binds):
    cursor.execute(sql, **binds)
    colunas = [c[0] for c in cursor.description]
    linhas = cursor.fetchall()
    if not linhas:
        print("    (nada)")
    for linha in linhas:
        print("    " + "  ".join(f"{c}={v}" for c, v in zip(colunas, linha) if v is not None))
    return linhas


SQL_CONSUMIDOR = """
SELECT c.CODCLI, k.CLIENTE, COUNT(*) AS CUPONS
  FROM PCPEDCECF c
  LEFT JOIN PCCLIENT k ON k.CODCLI = c.CODCLI
 WHERE c.DATA >= TRUNC(SYSDATE) - 7
 GROUP BY c.CODCLI, k.CLIENTE
 ORDER BY CUPONS DESC
 FETCH FIRST 3 ROWS ONLY
"""

def main():
    p = argparse.ArgumentParser(description="Compara os preços do WinThor para códigos de barras")
    p.add_argument("codigos", nargs="*")
    p.add_argument("--conexao", action="store_true", help="só testa a conexão")
    p.add_argument("--consumidor", action="store_true", help="mostra o cliente mais usado nos cupons do PDV (consumidor final)")
    args = p.parse_args()

    config.carregar_env()
    filial = config.ler("FILIAL")
    pool = conectar_oracle()
    with pool.acquire() as conexao:
        cursor = conexao.cursor()
        cursor.execute("SELECT SYS_CONTEXT('USERENV','CURRENT_SCHEMA'), BANNER FROM V$VERSION WHERE ROWNUM = 1")
        esquema, versao = cursor.fetchone()
        print(f"Conectado: esquema {esquema}; {versao}")
        if args.conexao:
            return
        if args.consumidor:
            print("Clientes mais usados nos cupons dos últimos 7 dias (o 1º costuma ser o consumidor final):")
            mostrar(cursor, SQL_CONSUMIDOR)
            return
        fonte = None
        if filial and args.codigos:
            try:
                fonte = FonteWinthor(filial)
                print(f"Região de preço {fonte.regiao}, cliente {fonte.codcli}")
            except BaseException as erro:
                print(f"Não deu para preparar a busca de preço: {erro}")
        print("Caixas (região de preço de cada um):")
        mostrar(cursor, SQL_CAIXAS)
        for codigo in args.codigos:
            print(f"\n== {codigo}")
            print("  Embalagens com esse código:")
            linhas = mostrar(cursor, SQL_EMBALAGEM, codigo=int(codigo))
            for codprod in sorted({l[1] for l in linhas}):
                print(f"  Preço por região do produto {codprod}:")
                mostrar(cursor, SQL_REGIAO, codprod=codprod)
            if fonte:
                try:
                    r = fonte.buscar(codigo)
                    print(f"  O terminal mostraria: {f'{r.nome} | {r.preco}' if r else 'produto não cadastrado'}")
                except Exception as erro:
                    print(f"  Função de preço do WinThor falhou: {erro}")


if __name__ == "__main__":
    main()
