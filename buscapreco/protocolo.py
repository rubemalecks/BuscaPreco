"""Protocolo TCP dos terminais de consulta Gertec (TC506, Busca Preço G2/G2S/G2E).

O terminal é o cliente: ele se conecta ao IP e à porta configurados no menu dele.
O servidor é este programa. Cada mensagem começa com "#" e não tem terminador.

    servidor -> "#ok"                      ao aceitar a conexão
    terminal -> "#tc506|<versão>"          modelo e versão (G2: "#bpg2s|...", "#bpg2e|...")
    servidor -> "#alwayslive"              pede conexão permanente
    terminal -> "#alwayslive_ok"
    terminal -> "#7891234567890"           código de barras lido
    servidor -> "#NOME DO PRODUTO|R$ 9,99" ou "#nfound"
    servidor -> "#live?"                   depois de um tempo sem conversa
    terminal -> "#live"

É o "protocolo TC501" da Gertec, o mesmo do TC501/502/505/506 e do Busca Preço G2/G2S/G2E. A Tanca (linha
VP: VP-240/240W/640W/650W) usa o mesmo protocolo básico na mesma porta (#ok, #MODELO|versão, #live?, #código,
#nome|preço, #nfound), sem #alwayslive. Fontes: manuais do desenvolvedor da Gertec (TC 506 S, Busca Preço G2 S),
manual do protocolo TC501 V2.2, manual do desenvolvedor da linha VP da Tanca. Testado num TC506E real.
"""

import unicodedata

NOME_COLUNAS = 20
NOME_LINHAS = 4
PRECO_COLUNAS = 20

OK = "#ok"
ALWAYSLIVE = "#alwayslive"
LIVE_PERGUNTA = "#live?"
NAO_ENCONTRADO = "#nfound"
INDISPONIVEL = "#PRECO INDISPONIVEL|CONSULTE O CAIXA"
SEM_PRECO = "NAO PRECIFICADO"  # linha do preço tem 20 colunas: "PRODUTO NAO PRECIFICADO" não cabe


def separar_mensagens(dados: str) -> list[str]:
    """Quebra o que chegou do socket em mensagens: cada uma começa com '#'."""
    partes = dados.split("#")
    return ["#" + p.strip("\r\n\x00 ") for p in partes[1:] if p.strip("\r\n\x00 ")]


def e_identificacao(msg: str) -> bool:
    """'#tc506|1.0', '#bpg2s|4.3.2 S'...: modelo e versão do terminal."""
    return "|" in msg and not msg[1:2].isdigit()


def familia(identificacao: str) -> str:
    """Pela identificação depois do #ok. Gertec: #tc501..#tc506e, #bpg2s, #bpg2e (aceitam #alwayslive).
    Tanca (linha VP) e outros usam o mesmo protocolo básico, sem #alwayslive."""
    modelo = identificacao.lstrip("#").split("|", 1)[0].lower()
    if modelo.startswith(("tc50", "bpg2", "bpg1")):
        return "gertec"
    if modelo.startswith(("vp", "tanca")):
        return "tanca"
    return "desconhecido"


def sem_acento(texto: str) -> str:
    """O visor dos terminais antigos não garante acento: troca 'ç' por 'c', 'ã' por 'a'..."""
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c)).encode("ascii", "replace").decode("ascii")


def formatar_preco(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def resposta_produto(nome: str, preco: float | None, acento: bool = False) -> str:
    """Monta '#NOME|R$ 9,99'. O nome ocupa até 4 linhas de 20 colunas; o terminal quebra sozinho."""
    nome = " ".join(nome.split())
    if not acento:
        nome = sem_acento(nome)
    nome = nome.replace("|", "/").replace("#", "")[: NOME_COLUNAS * NOME_LINHAS]
    texto_preco = formatar_preco(preco) if preco else SEM_PRECO
    return f"#{nome}|{texto_preco[:PRECO_COLUNAS]}"
