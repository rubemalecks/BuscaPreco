"""De onde vem o preço: fonte de teste (preço fixo) ou o banco do WinThor."""

import logging
from dataclasses import dataclass

from . import config

log = logging.getLogger("buscapreco")


@dataclass
class Produto:
    nome: str
    preco: float | None


class FonteTeste:
    """Responde qualquer código com um produto fixo. O código 0 simula produto não cadastrado."""

    def __init__(self, nome: str = "PRODUTO DE TESTE", preco: float = 9.99):
        self.nome = nome
        self.preco = preco

    def buscar(self, codigo: str) -> Produto | None:
        if codigo.strip("0") == "":
            return None
        return Produto(f"{self.nome} {codigo}", self.preco)


# O preço vem da função do próprio WinThor que busca preço por código de barras (BUSCAPRECOS: oferta da
# embalagem e programada, preço fixo da frente de caixa, cesta básica e política de desconto da 561 pelo
# cliente). Ela só lê. Devolve os preços separados por ';'; o primeiro é o preço de venda.
# Chamada sempre como o cliente consumidor final do caixa e quantidade 1.
SQL_PRECO = """
SELECT NVL(e.DESCRICAOECF, p.DESCRICAO) AS NOME,
       BUSCAPRECOS(:filial, :regiao, e.CODAUXILIAR, SYSDATE, 1, :codcli) AS PRECOS
  FROM PCEMBALAGEM e
  JOIN PCPRODUT p ON p.CODPROD = e.CODPROD
 WHERE e.CODAUXILIAR = :codigo
   AND e.CODFILIAL = :filial
   AND e.DTINATIVO IS NULL
   AND p.DTEXCLUSAO IS NULL
"""

# Região de preço da loja: a mais usada nos cupons recentes da filial; senão a dos caixas.
SQL_REGIAO = """
SELECT NUMREGIAO FROM (
  SELECT NUMREGIAO, COUNT(*) QT FROM PCPEDCECF
   WHERE DATA >= TRUNC(SYSDATE) - 30 AND CODFILIAL = :filial AND NUMREGIAO IS NOT NULL
   GROUP BY NUMREGIAO
  UNION ALL
  SELECT NUMREGIAO, 0 FROM PCCAIXA WHERE CODFILIAL = :filial AND NUMREGIAO IS NOT NULL
) ORDER BY QT DESC FETCH FIRST 1 ROWS ONLY
"""


def preco_da_lista(lista: str | None) -> float | None:
    """'12.9;12.9;...' -> 12.9 (o primeiro valor é o preço de venda)."""
    if not lista:
        return None
    primeiro = lista.split(";", 1)[0].strip().replace(",", ".")
    try:
        valor = float(primeiro)
    except ValueError:
        return None
    return valor if valor > 0 else None


def conectar_oracle():
    """Pool de conexões. Instant Client da pasta do programa, se houver; senão Python puro (ver oracle.py)."""
    from .oracle import iniciar

    oracledb, modo = iniciar()
    log.info("Oracle: modo %s", modo)

    esquema = config.ler("ORACLE_ESQUEMA")

    def ao_abrir(conexao, _tag):
        # números da função saem com ponto decimal, seja qual for o idioma do servidor
        conexao.cursor().execute("ALTER SESSION SET NLS_NUMERIC_CHARACTERS = '.,'")
        if esquema:
            conexao.cursor().execute(f'ALTER SESSION SET CURRENT_SCHEMA = "{esquema.upper()}"')

    # ORACLE_DSN: descrição importada do tnsnames.ora (configurar.py); senão servidor:porta/serviço.
    dsn = config.ler("ORACLE_DSN") or (
        f"{config.obrigatorio('ORACLE_HOST')}:{config.ler('ORACLE_PORTA', '1521')}/{config.obrigatorio('ORACLE_SERVICO')}"
    )
    return oracledb.create_pool(
        user=config.obrigatorio("ORACLE_USUARIO"),
        password=config.obrigatorio("ORACLE_SENHA"),
        dsn=dsn,
        min=1,
        max=4,
        increment=1,
        session_callback=ao_abrir,
        ping_interval=60,
    )


class BancoWinthor:
    """Conexão única com o banco, dividida por todos os terminais. Conecta na primeira consulta e reconecta
    sozinha: o servidor sobe mesmo com o banco fora do ar (ex.: Windows ligou antes do servidor do banco)."""

    def __init__(self):
        import threading

        self.pool = None
        self._trava = threading.Lock()
        self._regioes: dict[str, int] = {}

    def _pool(self):
        with self._trava:
            if self.pool is None:
                self.pool = conectar_oracle()
                log.info("Conectado ao banco do WinThor")
            return self.pool

    def regiao(self, filial: str) -> int:
        if filial not in self._regioes:
            with self._pool().acquire() as conexao:
                cursor = conexao.cursor()
                cursor.execute(SQL_REGIAO, filial=filial)
                linha = cursor.fetchone()
            if not linha:
                raise RuntimeError(f"não achei a região de preço da filial {filial}: rode o assistente de configuração")
            self._regioes[filial] = int(linha[0])
        return self._regioes[filial]

    def preco(self, filial: str, regiao: int, codcli: int, codigo: str) -> Produto | None:
        try:
            pool = self._pool()
            with pool.acquire() as conexao:
                cursor = conexao.cursor()
                cursor.execute(SQL_PRECO, codigo=int(codigo), filial=filial, regiao=regiao, codcli=codcli)
                linha = cursor.fetchone()
        except Exception:
            with self._trava:
                if self.pool is not None:
                    try:
                        self.pool.close(force=True)
                    except Exception:
                        pass
                self.pool = None  # tenta de novo na próxima consulta
            raise
        if linha is None:
            return None
        nome, precos = linha
        return Produto(nome or "", preco_da_lista(precos))


class FonteWinthor:
    """Preço de uma loja (filial, região de preço e cliente consumidor final) pela função do WinThor."""

    def __init__(self, filial: str, regiao: int | None = None, codcli: int | None = None, banco: BancoWinthor | None = None):
        self.filial = str(filial)
        self.codcli = int(codcli) if codcli not in (None, "") else int(config.ler("CODCLI_CONSUMIDOR", "1"))
        self.regiao = int(regiao) if regiao not in (None, "") else None
        self.banco = banco or BancoWinthor()

    def descricao(self) -> str:
        return f"WinThor, filial {self.filial}, região {self.regiao or '(descobre na 1ª consulta)'}, cliente {self.codcli}"

    def buscar(self, codigo: str) -> Produto | None:
        if self.regiao is None:
            self.regiao = self.banco.regiao(self.filial)
        return self.banco.preco(self.filial, self.regiao, self.codcli, codigo)
