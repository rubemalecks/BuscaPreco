"""Vários terminais: cada um, pelo IP, recebe o preço da loja dele; não cadastrado usa a padrão ou é recusado."""
import asyncio, os, socket, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from buscapreco.servidor import Servidor
from buscapreco.fontes import FonteTeste
from buscapreco.terminais import Terminal
from buscapreco.protocolo import separar_mensagens

eventos = []

def subir(aceitar):
    por_ip = {"127.0.0.2": (Terminal("Entrada", "127.0.0.2"), FonteTeste("LOJA B", 2.0)),
              "127.0.0.3": (Terminal("Desligado", "127.0.0.3", ativo=False), FonteTeste("NAO USA", 9.0))}
    srv = Servidor(FonteTeste("LOJA A", 1.0), por_ip=por_ip, aceitar_desconhecidos=aceitar, ao_evento=eventos.append)
    loop = asyncio.new_event_loop()
    s = loop.run_until_complete(asyncio.start_server(srv.atender, "127.0.0.1", 0))
    porta = s.sockets[0].getsockname()[1]
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return porta, srv

def consultar(porta, origem, codigo="789"):
    s = socket.socket(); s.settimeout(5); s.bind((origem, 0)); s.connect(("127.0.0.1", porta))
    with s:
        primeiro = s.recv(100)
        if not primeiro:
            return "recusado"
        s.sendall(b"#tc506e|4.4.4 S"); s.recv(100); s.sendall(b"#alwayslive_ok")
        s.sendall(f"#{codigo}".encode())
        return separar_mensagens(s.recv(200).decode("latin-1"))[0]

porta, srv = subir(aceitar=True)
a, b, c = consultar(porta, "127.0.0.1"), consultar(porta, "127.0.0.2"), consultar(porta, "127.0.0.3")
print("desconhecido:", a, "| Entrada:", b, "| desativado:", c)
assert a == "#LOJA A 789|R$ 1,00" and b == "#LOJA B 789|R$ 2,00" and c == "#LOJA A 789|R$ 1,00"
st = srv.situacoes["127.0.0.2"]
assert st.modelo == "tc506e 4.4.4 S" and st.consultas == 1 and "LOJA B" in st.ultimo_resultado, st
porta2, _ = subir(aceitar=False)
r = consultar(porta2, "127.0.0.1")
print("desconhecido com recusa:", r, "| cadastrado:", consultar(porta2, "127.0.0.2"))
assert r == "recusado"
print("OK: terminais separados,", len(eventos), "eventos")

# Dois terminais conectados ao mesmo tempo, consultando alternado: cada resposta volta só para quem perguntou.
porta3, _ = subir(aceitar=True)
def abrir(origem):
    s = socket.socket(); s.settimeout(5); s.bind((origem, 0)); s.connect(("127.0.0.1", porta3))
    s.recv(100); s.sendall(b"#tc506e|x"); s.recv(100); s.sendall(b"#alwayslive_ok")
    return s
t1, t2 = abrir("127.0.0.1"), abrir("127.0.0.2")
t1.sendall(b"#111"); t2.sendall(b"#222")
r2, r1 = t2.recv(200).decode(), t1.recv(200).decode()
t2.sendall(b"#333"); r2b = t2.recv(200).decode()
print("terminal 1 recebeu:", r1, "| terminal 2 recebeu:", r2, "e", r2b)
assert r1 == "#LOJA A 111|R$ 1,00" and r2 == "#LOJA B 222|R$ 2,00" and r2b == "#LOJA B 333|R$ 2,00"
t1.close(); t2.close()
print("OK: consultas simultâneas, cada resposta no terminal que consultou")

# Tanca: mesmo protocolo, sem #alwayslive
from buscapreco.protocolo import familia
assert familia("#tc506e|4.4.4 S") == familia("#bpg2s|4.3.2 S") == familia("#tc502|4,0") == "gertec"
assert familia("#VP240|1.23") == "tanca" and familia("#xyz|1") == "desconhecido"
porta4, _ = subir(aceitar=True)
s = socket.create_connection(("127.0.0.1", porta4), timeout=5)
assert s.recv(100) == b"#ok"
s.sendall(b"#VP240|1.23")
s.settimeout(1)
try:
    extra = s.recv(100)
except socket.timeout:
    extra = b""
assert extra == b"", extra   # não manda #alwayslive para Tanca
s.settimeout(5)
s.sendall(b"#555")
print("Tanca VP240:", s.recv(200).decode())
s.close()
print("OK: Tanca sem #alwayslive")
