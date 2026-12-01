"""Abre as janelas do ícone da bandeja (consultas, terminais, log), faz consultas por um terminal simulado
no servidor que estiver rodando e salva uma imagem de cada janela.

Uso: python ferramentas/capturar_bandeja.py <pasta de saída> <porta> <código> [<código> ...]
"""

import ctypes
import os
import socket
import sys
import time
from pathlib import Path

ctypes.windll.shcore.SetProcessDpiAwareness(2)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import ImageGrab  # noqa: E402

from buscapreco import bandeja  # noqa: E402

SAIDA, PORTA, CODIGOS = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
SAIDA.mkdir(parents=True, exist_ok=True)


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


def foto(raiz, janela, nome):
    janela.attributes("-topmost", True)
    for _ in range(40):
        raiz.update()
        time.sleep(0.05)
    hwnd = int(janela.wm_frame(), 16)
    r = RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
    ImageGrab.grab(bbox=(r.l, r.t, r.r, r.b), all_screens=True).save(SAIDA / nome)
    janela.attributes("-topmost", False)
    print("tela:", SAIDA / nome)


with socket.create_connection(("127.0.0.1", PORTA), timeout=10) as s:
    s.recv(100)
    s.sendall(b"#tc506e|simulador")
    s.recv(100)
    s.sendall(b"#alwayslive_ok")
    for codigo in CODIGOS:
        s.sendall(f"#{codigo}".encode())
        print(codigo, "->", s.recv(200).decode("latin-1"))
    time.sleep(1)

    b = bandeja.Bandeja()
    b.mostrar_consultas()
    foto(b.raiz, b.janela_consultas, "bandeja-consultas.png")
    b.mostrar_terminais()
    foto(b.raiz, b.janela_terminais, "bandeja-terminais.png")
    b.mostrar_log()
    foto(b.raiz, b.janela_log, "bandeja-log.png")
    b.raiz.destroy()
