"""Percorre o assistente com o banco configurado e um terminal simulado e salva uma imagem de cada passo.

Uso: python ferramentas/capturar_telas.py <pasta de saída> [código de barras]
As imagens mostram dados da loja: não versionar.
"""

import ctypes
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

ctypes.windll.shcore.SetProcessDpiAwareness(2)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import ImageGrab  # noqa: E402

from buscapreco import assistente, cofre, config  # noqa: E402

SAIDA = Path(sys.argv[1])
CODIGO = sys.argv[2] if len(sys.argv) > 2 else "7891035800214"
SAIDA.mkdir(parents=True, exist_ok=True)
config.carregar_env()
DSN, USUARIO, SENHA = config.ler("ORACLE_DSN"), config.ler("ORACLE_USUARIO"), config.ler("ORACLE_SENHA")
pasta = Path(tempfile.mkdtemp())
cofre.pasta_dados = lambda: pasta
assistente.messagebox.askyesno = lambda *a, **k: True
assistente.rodar_oculto = lambda *a: type("R", (), {"returncode": 1, "stderr": ""})()


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


def esperar(raiz, condicao, segundos=30):
    fim = time.time() + segundos
    while time.time() < fim:
        raiz.update()
        if condicao():
            return True
        time.sleep(0.05)
    return False


def foto(raiz, nome):
    for _ in range(20):
        raiz.update()
        time.sleep(0.03)
    hwnd = int(raiz.wm_frame(), 16)
    r = RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))  # sem a sombra
    ImageGrab.grab(bbox=(r.l, r.t, r.r, r.b), all_screens=True).save(SAIDA / nome)
    print("tela:", SAIDA / nome)


def texto(a):
    return a.log_atual.get("1.0", "end")


raiz = assistente.tk.Tk()
raiz.attributes("-topmost", True)
a = assistente.Assistente(raiz)
a.salvo = {}
foto(raiz, "1-banco-vazio.png")
if DSN.startswith("("):
    a.conexoes["TESTE   (tnsnames.ora)"] = DSN
    a._atualizar_tns("TESTE   (tnsnames.ora)")
    a.modo_conexao.set("tns")
a._modo_conexao()
a.e_usuario.delete(0, "end")
a.e_usuario.insert(0, USUARIO)
a.e_senha.delete(0, "end")
a.e_senha.insert(0, SENHA)
a._testar_banco()
esperar(raiz, lambda: "Permissão" in texto(a) or "✗" in texto(a))
foto(raiz, "1-banco-testado.png")
a.avancar()
a.e_codigo.insert(0, CODIGO)
a._testar_preco()
foto(raiz, "2-loja.png")
a.avancar()
a.e_porta_term.delete(0, "end")
a.e_porta_term.insert(0, "6597")
a.iniciar_teste_terminal()
esperar(raiz, lambda: "Esperando" in texto(a), 10)
with socket.create_connection(("127.0.0.1", 6597), timeout=10) as s:
    s.recv(100)
    s.sendall(b"#tc506e|4.4.4 S")
    s.recv(100)
    s.sendall(b"#alwayslive_ok")
    s.sendall(f"#{CODIGO}".encode())
    esperar(raiz, lambda: a.terminal_testado, 15)
    s.recv(200)
    foto(raiz, "3-terminais.png")
a.avancar()
foto(raiz, "4-concluir.png")
a._limpar_env_antigo = lambda: None
a.gravar()
foto(raiz, "4-concluido.png")
raiz.destroy()
for arquivo in pasta.iterdir():
    arquivo.unlink()
pasta.rmdir()
