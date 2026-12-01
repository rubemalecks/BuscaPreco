"""Verificações do assistente de configuração: conexão, esquema do WinThor, permissão na função de preço,
filiais, região de preço, consumidor final e um preço de teste. Sem tela: o assistente só mostra o resultado."""

import socket
from dataclasses import dataclass, field

from .fontes import SQL_PRECO, SQL_REGIAO, preco_da_lista
from .oracle import explicar, iniciar

SQL_DONO = """
SELECT OWNER FROM ALL_TABLES WHERE TABLE_NAME = 'PCEMBALAGEM'
 ORDER BY CASE WHEN OWNER = :e THEN 0 WHEN OWNER = USER THEN 1 WHEN OWNER LIKE 'WINT%' THEN 2 ELSE 3 END
"""
SQL_FUNCAO = """
SELECT COUNT(*) FROM ALL_OBJECTS WHERE OWNER = :dono AND OBJECT_NAME = 'BUSCAPRECOS' AND OBJECT_TYPE = 'FUNCTION'
"""
SQL_FILIAIS = """
SELECT CODIGO, NVL(FANTASIA, RAZAOSOCIAL) || ' - ' || CIDADE || '/' || UF
  FROM PCFILIAL WHERE DTEXCLUSAO IS NULL AND CODIGO <> '99' ORDER BY LPAD(CODIGO, 2, '0')
"""
SQL_CONSUMIDOR = """
SELECT CODCLI, NVL(k.CLIENTE, '?') FROM (
  SELECT c.CODCLI, COUNT(*) QT FROM PCPEDCECF c
   WHERE c.DATA >= TRUNC(SYSDATE) - 7 AND c.CODFILIAL = :filial
   GROUP BY c.CODCLI ORDER BY QT DESC FETCH FIRST 1 ROWS ONLY
) x LEFT JOIN PCCLIENT k USING (CODCLI)
"""


@dataclass
class Banco:
    dsn: str
    usuario: str
    senha: str
    esquema: str = ""
    conexao: object = None
    dono: str = ""
    versao: str = ""
    modo: str = ""
    avisos: list[str] = field(default_factory=list)

    def conectar(self) -> None:
        oracledb, self.modo = iniciar()
        try:
            self.conexao = oracledb.connect(user=self.usuario, password=self.senha, dsn=self.dsn)
        except Exception as erro:
            raise RuntimeError(explicar(erro)) from None
        cursor = self.conexao.cursor()
        cursor.execute("ALTER SESSION SET NLS_NUMERIC_CHARACTERS = '.,'")
        cursor.execute("SELECT BANNER FROM V$VERSION WHERE ROWNUM = 1")
        self.versao = cursor.fetchone()[0]
        cursor.execute(SQL_DONO, e=self.esquema.upper())
        linha = cursor.fetchone()
        if not linha:
            raise RuntimeError("O usuário conecta, mas não enxerga as tabelas do WinThor (PCEMBALAGEM).")
        self.dono = linha[0]
        cursor.execute(f'ALTER SESSION SET CURRENT_SCHEMA = "{self.dono}"')

    def tem_funcao_preco(self) -> bool:
        cursor = self.conexao.cursor()
        cursor.execute(SQL_FUNCAO, dono=self.dono)
        return cursor.fetchone()[0] > 0

    def comando_permissao(self) -> str:
        return f"GRANT EXECUTE ON {self.dono}.BUSCAPRECOS TO {self.usuario.upper()};"

    def filiais(self) -> list[tuple[str, str]]:
        cursor = self.conexao.cursor()
        cursor.execute(SQL_FILIAIS)
        return [(str(c), n) for c, n in cursor]

    def regiao(self, filial: str) -> int | None:
        cursor = self.conexao.cursor()
        cursor.execute(SQL_REGIAO, filial=filial)
        linha = cursor.fetchone()
        return int(linha[0]) if linha else None

    def consumidor(self, filial: str) -> tuple[int, str] | None:
        cursor = self.conexao.cursor()
        try:
            cursor.execute(SQL_CONSUMIDOR, filial=filial)
        except Exception:
            return None  # loja sem PDV do WinThor: o usuário informa
        linha = cursor.fetchone()
        return (int(linha[0]), linha[1]) if linha else None

    def preco(self, filial: str, regiao: int, codcli: int, codigo: str) -> tuple[str, float | None] | None:
        cursor = self.conexao.cursor()
        cursor.execute(SQL_PRECO, codigo=int(codigo), filial=filial, regiao=regiao, codcli=codcli)
        linha = cursor.fetchone()
        return (linha[0], preco_da_lista(linha[1])) if linha else None

    def fechar(self) -> None:
        if self.conexao:
            try:
                self.conexao.close()
            except Exception:
                pass
            self.conexao = None


def ip_deste_pc(destino: str = "8.8.8.8") -> str:
    """IP da placa de rede usada para chegar ao destino (não envia nada)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((destino, 1))
        return s.getsockname()[0]
    except OSError:
        return socket.gethostbyname(socket.gethostname())
    finally:
        s.close()


def porta_livre(porta: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("0.0.0.0", porta))
        return True
    except OSError:
        return False
    finally:
        s.close()
