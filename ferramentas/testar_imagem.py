"""Teste: o terminal aceita mensagem (#mesg) e imagem (#gif) pela rede?

Uso (com o servidor do BuscaPreco PARADO, porque este teste usa a mesma porta):
    python ferramentas/testar_imagem.py [porta] [imagem]

Espera o terminal conectar, faz a apresentação e manda, um por vez, com 8 segundos para olhar o visor:
  1. #mesg com duas linhas de texto
  2. #gif com a imagem em GIF
  3. #gif com a imagem em BMP
  4. #gif com a imagem em JPEG
Mostra tudo o que o terminal responde (#mesg_ok, #gif_ok, #img_error...). Depois de cada envio, passe um produto
para ver se o terminal continua respondendo.

Layout dos comandos (de servidores de código aberto para o Busca Preço G2 S; não confirmado no TC506 E):
  #mesg <chr(48+tamanho)>linha1 <chr(48+tamanho)>linha2 <chr(48+segundos)> "0"
  #gif <índice 2 hex><loops 2 hex><tempo 2 hex><tamanho 6 hex>"0000" 0x17 <bytes da imagem>
  índice 00 = mostra já; 01..FE = rodízio da tela de espera; FF = limpa o rodízio.
"""

import io
import socket
import sys
import time
from pathlib import Path

from PIL import Image

RAIZ = Path(__file__).resolve().parent.parent
PORTA = int(sys.argv[1]) if len(sys.argv) > 1 else 6500
IMAGEM = Path(sys.argv[2]) if len(sys.argv) > 2 else RAIZ / "recursos" / "logo.png"


def mesg(linha1: str, linha2: str, segundos: int = 8) -> bytes:
    return ("#mesg" + chr(48 + len(linha1)) + linha1 + chr(48 + len(linha2)) + linha2
            + chr(48 + segundos) + "0").encode("ascii")


def gif(dados: bytes, indice: int = 0, loops: int = 1, tempo: int = 8) -> bytes:
    return (f"#gif{indice:02X}{loops:02X}{tempo:02X}{len(dados):06X}0000".encode("ascii") + b"\x17" + dados)


def imagem(formato: str) -> bytes:
    """Logo centralizado numa tela 320x240 de fundo branco, no formato pedido."""
    tela = Image.new("RGB", (320, 240), "white")
    logo = Image.open(IMAGEM).convert("RGBA")
    logo.thumbnail((200, 200))
    tela.paste(logo, ((320 - logo.width) // 2, (240 - logo.height) // 2), logo)
    saida = io.BytesIO()
    if formato in ("GIF", "BMP"):  # 256 cores: o BMP colorido passaria do limite de 124 KB
        tela.convert("P", palette=Image.ADAPTIVE).save(saida, formato)
    else:
        tela.save(saida, formato, **({"quality": 85} if formato == "JPEG" else {}))
    return saida.getvalue()


def ouvir(conexao: socket.socket, segundos: float) -> None:
    fim = time.time() + segundos
    conexao.settimeout(0.5)
    while time.time() < fim:
        try:
            dados = conexao.recv(4096)
        except socket.timeout:
            continue
        if not dados:
            print("   ! o terminal desconectou")
            raise ConnectionError
        print("   terminal ->", dados[:200])
        for parte in dados.split(b"#")[1:]:
            if parte.isdigit():  # consulta: responde para o terminal não travar
                conexao.sendall(b"#TESTE DE IMAGEM|R$ 0,00")
            elif parte == b"live":
                pass


def main():
    envios = [("#mesg (texto)", mesg("SUPERMERCADO", "CONSULTE AQUI")),
              ("#gif com GIF", gif(imagem("GIF"))),
              ("#gif com BMP", gif(imagem("BMP"))),
              ("#gif com JPEG", gif(imagem("JPEG")))]
    servidor = socket.socket()
    servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor.bind(("0.0.0.0", PORTA))
    servidor.listen()
    print(f"Esperando o terminal na porta {PORTA} (pode levar até 1 minuto)...")
    passo = 0
    while passo < len(envios):
        conexao, (ip, _p) = servidor.accept()
        print(f"\nTerminal {ip} conectou")
        try:
            conexao.sendall(b"#ok")
            ouvir(conexao, 2)
            conexao.sendall(b"#alwayslive")
            ouvir(conexao, 2)
            while passo < len(envios):
                nome, comando = envios[passo]
                passo += 1
                print(f"\n[{passo}/{len(envios)}] {nome}: {len(comando)} bytes. Olhe o visor.")
                conexao.sendall(comando)
                ouvir(conexao, 8)
        except (ConnectionError, OSError):
            print("   (esperando reconectar para o próximo teste)")
        finally:
            conexao.close()
    print("\nFim. Anote o que apareceu no visor em cada passo.")


if __name__ == "__main__":
    main()
