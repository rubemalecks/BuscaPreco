"""Percorre o assistente de configuração sem clicar, usando o banco da configuração atual (.env ou config.dat).

Uso: python testes/teste_assistente.py      (precisa de um banco acessível; sem configuração, o teste é pulado)
Grava config.dat de teste numa pasta temporária e apaga no fim.
"""

import os
import socket
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from buscapreco import assistente, cofre, config  # noqa: E402

config.carregar_env()
DSN, USUARIO, SENHA = config.ler("ORACLE_DSN"), config.ler("ORACLE_USUARIO"), config.ler("ORACLE_SENHA")
CODIGO = os.environ.get("CODIGO_TESTE", "7891035800214")
if not (DSN and USUARIO and SENHA):
    print("Sem banco configurado: teste pulado.")
    sys.exit(0)

pasta = Path(tempfile.mkdtemp())
cofre.pasta_dados = lambda: pasta  # não mexe na configuração real
assistente.messagebox.askyesno = lambda *a, **k: True
assistente.messagebox.showinfo = assistente.messagebox.showwarning = lambda *a, **k: None
assistente.messagebox.showerror = lambda *a, **k: print("ERRO NA TELA:", a)
assistente.rodar_oculto = lambda *a: type("R", (), {"returncode": 1, "stderr": ""})()  # sem schtasks/netsh


def esperar(raiz, condicao, segundos=30):
    fim = time.time() + segundos
    while time.time() < fim:
        raiz.update()
        if condicao():
            return True
        time.sleep(0.05)
    return False


def texto_log(a):
    return a.log_atual.get("1.0", "end")


raiz = assistente.tk.Tk()
a = assistente.Assistente(raiz)
a.salvo = {}

# Passo 1: banco (descrição do tnsnames.ora ou servidor:porta/serviço)
if DSN.startswith("("):
    a.conexoes["TESTE"] = DSN
    a._atualizar_tns("TESTE")
    a.modo_conexao.set("tns")
    campos = []
else:
    a.modo_conexao.set("manual")
    host_porta, _, servico = DSN.partition("/")
    host, _, porta = host_porta.partition(":")
    campos = [(a.e_host, host), (a.e_porta, porta or "1521"), (a.e_servico, servico)]
a._modo_conexao()
for campo, valor in campos + [(a.e_usuario, USUARIO), (a.e_senha, SENHA)]:
    campo.delete(0, "end")
    campo.insert(0, valor)
a._testar_banco()
ok = esperar(raiz, lambda: "Permissão na função" in texto_log(a) or "✗" in texto_log(a))
assert ok, "teste do banco não terminou: " + texto_log(a)
print(texto_log(a).strip())
assert "✓ Permissão na função" in texto_log(a)
a.avancar()

# Passo 2: loja sugerida e preço
print("filial:", a.cb_filial.get(), "| região:", a.e_regiao.get(), "| consumidor:", a.e_codcli.get())
a.e_codigo.insert(0, CODIGO)
a._testar_preco()
print(texto_log(a).strip())
assert "R$" in texto_log(a) or "não cadastrado" in texto_log(a)
a.avancar()

# Passo 3: terminal simulado
a.e_porta_term.delete(0, "end")
a.e_porta_term.insert(0, "6599")
a.iniciar_teste_terminal()
assert esperar(raiz, lambda: "Esperando os terminais" in texto_log(a), 10)
with socket.create_connection(("127.0.0.1", 6599), timeout=10) as s:
    assert s.recv(100) == b"#ok"
    s.sendall(b"#tc506e|teste")
    s.recv(100)
    s.sendall(b"#alwayslive_ok")
    s.sendall(f"#{CODIGO}".encode())
    assert esperar(raiz, lambda: a.terminal_testado, 15), "terminal simulado não recebeu preço"
    print("terminal recebeu:", s.recv(200).decode("latin-1"))
    raiz.update()
assert any(x.ip == "127.0.0.1" for x in a.terminais), "terminal novo não entrou na lista"
print("lista de terminais:", [(x.nome, x.ip) for x in a.terminais])
a.avancar()

# Passo 4: gravar criptografado
a._limpar_env_antigo = lambda: None  # não mexe no .env real
a.gravar()
dados = cofre.arquivo_config().read_bytes()
assert SENHA.encode() not in dados and USUARIO.encode() not in dados, "senha ou usuário legível no arquivo!"
lido = cofre.ler()
assert lido["ORACLE_SENHA"] == SENHA and lido["FILIAL"] and lido["NUMREGIAO"]
assert "127.0.0.1" in lido["TERMINAIS"] and lido["ACEITAR_DESCONHECIDOS"] == "S"
print(texto_log(a).strip())
print("config.dat:", len(dados), "bytes, ilegível; chaves:", sorted(lido))
raiz.destroy()
for arquivo in pasta.iterdir():
    arquivo.unlink()
pasta.rmdir()
print("OK: assistente completo")
