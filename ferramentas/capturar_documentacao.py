"""Gera as imagens da documentação (docs/telas) só com dados fictícios: sem banco, sem terminal de verdade.

Uso: python ferramentas/capturar_documentacao.py
O banco é trocado por um falso (loja, produtos e preços inventados) e o terminal é simulado; a pasta de dados é
temporária e o caminho mostrado nas janelas vira o do programa instalado.
"""

import ctypes
import json
import os
import socket
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

ctypes.windll.shcore.SetProcessDpiAwareness(2)
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PIL import ImageGrab  # noqa: E402

from buscapreco import assistente, bandeja, cofre  # noqa: E402

SAIDA = RAIZ / "docs" / "telas"
SAIDA.mkdir(parents=True, exist_ok=True)
PASTA = Path(tempfile.mkdtemp())
CAMINHO_INSTALADO = r"C:\ProgramData\BuscaPreco"
cofre.pasta_dados = lambda: PASTA

PRODUTOS = {  # códigos e preços inventados
    "7890000000017": ("ARROZ TIPO 1 5KG", 24.90),
    "7890000000024": ("FEIJAO CARIOCA 1KG", 7.49),
    "7890000000031": ("CAFE TORRADO 500G", 18.90),
    "7890000000048": ("LEITE INTEGRAL 1L", 4.99),
    "7890000000055": ("BISCOITO RECHEADO 140G", None),
}


class BancoFicticio:
    """Responde como o banco do WinThor responderia, com dados inventados."""

    def __init__(self, dsn, usuario, senha, esquema=""):
        self.dsn, self.usuario, self.senha, self.esquema = dsn, usuario, senha, esquema
        self.dono, self.modo, self.avisos, self.conexao = "WINTHOR", "thick", [], None
        self.versao = "Oracle Database 19c Standard Edition 2 Release 19.0.0.0.0 - Production"

    def conectar(self):
        time.sleep(0.3)

    def tem_funcao_preco(self):
        return True

    def comando_permissao(self):
        return f"GRANT EXECUTE ON {self.dono}.BUSCAPRECOS TO {self.usuario.upper()};"

    def filiais(self):
        return [("1", "MERCADO EXEMPLO - CENTRO/UF"), ("2", "MERCADO EXEMPLO - BAIRRO/UF")]

    def regiao(self, filial):
        return 1

    def consumidor(self, filial):
        return (1, "CONSUMIDOR FINAL")

    def preco(self, filial, regiao, codcli, codigo):
        return PRODUTOS.get(codigo)

    def fechar(self):
        pass


assistente.Banco = BancoFicticio
assistente.procurar_tnsnames = lambda: []
assistente.ip_deste_pc = lambda *a: "10.0.0.50"
assistente.messagebox.askyesno = lambda *a, **k: True
assistente.rodar_oculto = lambda *a: type("R", (), {"returncode": 1, "stderr": ""})()


class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


def trocar_caminho(widget):
    """Mostra o caminho do programa instalado no lugar da pasta temporária."""
    try:
        texto = widget.cget("text")
        if isinstance(texto, str) and str(PASTA) in texto:
            widget.configure(text=texto.replace(str(PASTA), CAMINHO_INSTALADO))
    except tk.TclError:
        pass
    for filho in widget.winfo_children():
        trocar_caminho(filho)


def foto(raiz, janela, nome):
    janela.attributes("-topmost", True)
    for _ in range(30):
        raiz.update()
        time.sleep(0.04)
    trocar_caminho(janela)
    raiz.update()
    hwnd = int(janela.wm_frame(), 16)
    r = RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))  # sem a sombra
    ImageGrab.grab(bbox=(r.l, r.t, r.r, r.b), all_screens=True).save(SAIDA / nome)
    janela.attributes("-topmost", False)
    print("tela:", SAIDA / nome)


def esperar(raiz, condicao, segundos=30):
    fim = time.time() + segundos
    while time.time() < fim:
        raiz.update()
        if condicao():
            return True
        time.sleep(0.05)
    return False


# ---------- assistente ----------
raiz = tk.Tk()
a = assistente.Assistente(raiz)
a.salvo = {}
texto = lambda: a.log_atual.get("1.0", "end")  # noqa: E731
a.conexoes["LOJA   (tnsnames.ora)"] = ("(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=10.0.0.20)(PORT=1521))"
                                       "(CONNECT_DATA=(SERVICE_NAME=wint)))")
a._atualizar_tns("LOJA   (tnsnames.ora)")
a.modo_conexao.set("tns")
a._modo_conexao()
a.e_usuario.insert(0, "BUSCAPRECO")
a.e_senha.insert(0, "senha-de-exemplo")
a._testar_banco()
esperar(raiz, lambda: "Permissão" in texto() or "✗" in texto())
foto(raiz, raiz, "1-banco.png")
a.avancar()
esperar(raiz, lambda: False, 1)
a.e_codigo.insert(0, "7890000000017")
a._testar_preco()
esperar(raiz, lambda: "24,90" in texto(), 10)
foto(raiz, raiz, "2-loja.png")
a.avancar()
a.e_porta_term.delete(0, "end")
a.e_porta_term.insert(0, "6596")
a.iniciar_teste_terminal()
esperar(raiz, lambda: "Esperando" in texto(), 10)
with socket.create_connection(("127.0.0.1", 6596), timeout=10) as s:
    s.recv(100)
    s.sendall(b"#tc506e|4.4.4 S")
    s.recv(100)
    s.sendall(b"#alwayslive_ok")
    s.sendall(b"#7890000000017")
    esperar(raiz, lambda: a.terminal_testado, 15)
    s.recv(200)
    esperar(raiz, lambda: False, 1)
    foto(raiz, raiz, "3-terminais.png")
a.avancar()
foto(raiz, raiz, "4-concluir.png")
raiz.destroy()

# ---------- janelas do ícone da bandeja ----------
for arquivo in PASTA.iterdir():
    if arquivo.is_file():
        arquivo.unlink()
hoje = time.strftime("%Y-%m-%d")
(PASTA / "consultas").mkdir(exist_ok=True)
consultas = [
    ("08:02:11", "Entrada", "7890000000017", "ok"), ("08:05:40", "Hortifruti", "7890000000048", "ok"),
    ("08:07:03", "Entrada", "7890000000055", "não precificado"), ("08:09:27", "Padaria", "7890000000024", "ok"),
    ("08:12:58", "Entrada", "7899999999999", "não cadastrado"), ("08:15:34", "Hortifruti", "7890000000031", "ok"),
]
ips = {"Entrada": "10.0.0.31", "Hortifruti": "10.0.0.32", "Padaria": "10.0.0.33"}
with open(PASTA / "consultas" / f"{hoje}.jsonl", "w", encoding="utf-8") as f:
    for hora, term, codigo, resultado in consultas:
        nome, preco = PRODUTOS.get(codigo, ("", None))
        f.write(json.dumps({"hora": hora, "terminal": term, "ip": ips[term], "codigo": codigo, "produto": nome,
                            "preco": preco, "resultado": resultado}, ensure_ascii=False) + "\n")
status = {"atualizado": time.strftime("%d/%m %H:%M:%S"), "epoch": time.time(), "porta": 6500, "terminais": [
    {"nome": "Entrada", "ip": "10.0.0.31", "conectado": True, "modelo": "tc506e 4.4.4 S", "consultas": 3,
     "ultima_consulta": "08:12:58  7899999999999", "ultimo_resultado": "não cadastrado", "extras": {}},
    {"nome": "Hortifruti", "ip": "10.0.0.32", "conectado": True, "modelo": "tc506e 4.4.4 S", "consultas": 2,
     "ultima_consulta": "08:15:34  7890000000031", "ultimo_resultado": "CAFE TORRADO 500G  R$ 18,90", "extras": {}},
    {"nome": "Padaria", "ip": "10.0.0.33", "conectado": False, "modelo": "tc506e 4.4.4 S", "consultas": 1,
     "ultima_consulta": "08:09:27  7890000000024", "ultimo_resultado": "FEIJAO CARIOCA 1KG  R$ 7,49", "extras": {}},
]}
(PASTA / "status.json").write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
data = time.strftime("%d/%m/%Y")
(PASTA / "buscapreco.log").write_text("\n".join([
    f"{data} 08:00:01 Escutando em 0.0.0.0:6500 (WinThor, filial 1, região 1, cliente 1; 3 terminal(is) cadastrado(s))",
    f"{data} 08:00:03 Entrada (10.0.0.31) conectou",
    f"{data} 08:00:03 Entrada identificado: tc506e 4.4.4 S (gertec)",
    f"{data} 08:02:11 Entrada (10.0.0.31) -> #7890000000017",
    f"{data} 08:02:11 Entrada (10.0.0.31) <- #ARROZ TIPO 1 5KG|R$ 24,90",
    f"{data} 08:07:03 PRODUTO NÃO PRECIFICADO: código 7890000000055, BISCOITO RECHEADO 140G "
    "(consultado no Entrada, 10.0.0.31)",
    f"{data} 08:12:58 PRODUTO NÃO CADASTRADO: código 7899999999999 (consultado no Entrada, 10.0.0.31)",
]) + "\n", encoding="utf-8")

b = bandeja.Bandeja()
b.mostrar_consultas()
foto(b.raiz, b.janela_consultas, "bandeja-consultas.png")
b.mostrar_terminais()
foto(b.raiz, b.janela_terminais, "bandeja-terminais.png")
b.mostrar_log()
foto(b.raiz, b.janela_log, "bandeja-log.png")
b.raiz.destroy()
