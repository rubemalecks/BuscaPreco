"""Sobe o servidor numa porta livre e conversa com ele como um terminal faria."""
import asyncio, socket, threading, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from buscapreco.servidor import Servidor
from buscapreco.fontes import FonteTeste
from buscapreco.protocolo import separar_mensagens

def subir():
    loop = asyncio.new_event_loop()
    srv = Servidor(FonteTeste("Arroz Tipo 1 São João 5kg", 1234.5), live_segundos=1)
    server = loop.run_until_complete(asyncio.start_server(srv.atender, "127.0.0.1", 0))
    porta = server.sockets[0].getsockname()[1]
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return porta

def rx(s):
    return separar_mensagens(s.recv(1024).decode("latin-1"))

porta = subir()
with socket.create_connection(("127.0.0.1", porta), timeout=5) as s:
    assert rx(s) == ["#ok"]
    s.sendall(b"#tc506|1.0"); assert rx(s) == ["#alwayslive"]
    s.sendall(b"#alwayslive_ok")
    s.sendall(b"#7891234567890"); r = rx(s); print(r)
    assert r == ["#Arroz Tipo 1 Sao Joao 5kg 7891234567890|R$ 1.234,50"], r
    s.sendall(b"#0"); assert rx(s) == ["#nfound"]
    assert rx(s) == ["#live?"]          # 1 s sem conversa
    s.sendall(b"#live")
print("OK: handshake, consulta, nfound e live?")
