"""Simula um terminal Gertec para testar o servidor sem o aparelho.

Uso:
    python -m buscapreco.simulador 7891234567890 0       (consulta os códigos e sai)
    python -m buscapreco.simulador                       (digite os códigos; vazio sai)
"""

import argparse
import socket

from .protocolo import separar_mensagens


def receber(s: socket.socket) -> list[str]:
    return separar_mensagens(s.recv(1024).decode("latin-1"))


def main():
    p = argparse.ArgumentParser(description="Terminal Gertec simulado")
    p.add_argument("codigos", nargs="*")
    p.add_argument("--ip", default="127.0.0.1")
    p.add_argument("--porta", type=int, default=6500)
    p.add_argument("--modelo", default="#tc506|simulador")
    args = p.parse_args()

    with socket.create_connection((args.ip, args.porta), timeout=10) as s:
        print("servidor:", receber(s))
        s.sendall(args.modelo.encode())
        msgs = receber(s)
        print("servidor:", msgs)
        if "#alwayslive" in msgs:
            s.sendall(b"#alwayslive_ok")

        codigos = args.codigos or iter(lambda: input("código: ").strip(), "")
        for codigo in codigos:
            s.sendall(f"#{codigo}".encode())
            for msg in receber(s):
                if msg == "#nfound":
                    print(f"{codigo}: produto não cadastrado")
                elif "|" in msg:
                    nome, preco = msg[1:].split("|", 1)
                    print(f"{codigo}: {nome}  ->  {preco}")
                else:
                    print(f"{codigo}: {msg}")


if __name__ == "__main__":
    main()
