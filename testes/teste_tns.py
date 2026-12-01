"""Leitura do tnsnames.ora: várias conexões, comentários, alias duplo e SID."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from buscapreco.tns import ler_tnsnames, resumo

TEXTO = """
# banco de teste
TESTE =
  (DESCRIPTION =
    (ADDRESS_LIST =
      (ADDRESS = (PROTOCOL = TCP)(HOST = 10.0.0.20)(PORT = 1521))
    )
    (CONNECT_DATA =
      (SERVICE_NAME = teste)
    )
  )

PRODUCAO, WINTHOR.local = (DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=10.0.0.5)(PORT=1522))(CONNECT_DATA=(SID=orcl)))  # antigo
"""
c = ler_tnsnames(TEXTO)
assert sorted(c) == ["PRODUCAO", "TESTE", "WINTHOR.LOCAL"], sorted(c)
assert resumo(c["TESTE"]) == "10.0.0.20:1521/teste", resumo(c["TESTE"])
assert resumo(c["PRODUCAO"]) == "10.0.0.5:1522/orcl"
assert c["TESTE"].startswith("(DESCRIPTION=(ADDRESS_LIST=") and " " not in c["TESTE"]
print("OK:", {k: resumo(v) for k, v in c.items()})
