"""Servidor de consulta de preço para terminais Gertec (TC506, TC506E, Busca Preço G2...).

Vários terminais ao mesmo tempo; cada um reconhecido pelo IP, com a loja dele (ver terminais.py).

Uso:
    python -m buscapreco.servidor                       (configuração do assistente ou do .env)
    python -m buscapreco.servidor --fonte teste --porta 6500 --preco 12.5 --nome "ARROZ 5KG"
"""

import argparse
import asyncio
import json
import logging
import time
from dataclasses import asdict

from . import config, protocolo, terminais
from .fontes import BancoWinthor, FonteTeste, FonteWinthor
from .terminais import Situacao, Terminal, agora

log = logging.getLogger("buscapreco")

ENCODING = "latin-1"  # o terminal manda e recebe bytes simples; latin-1 nunca falha na leitura


class Servidor:
    """fonte_padrao: loja de quem não está na lista. por_ip: {ip: (Terminal, fonte)}.
    ao_evento(situacao): chamado a cada mudança (o assistente usa para mostrar os terminais na tela)."""

    def __init__(self, fonte_padrao, live_segundos: int = 120, alwayslive: bool = True, acento: bool = False,
                 por_ip: dict | None = None, aceitar_desconhecidos: bool = True, ao_evento=None,
                 arquivo_status=None):
        self.fonte_padrao = fonte_padrao
        self.live_segundos = live_segundos
        self.alwayslive = alwayslive
        self.acento = acento
        self.por_ip = por_ip or {}
        self.aceitar_desconhecidos = aceitar_desconhecidos
        self.ao_evento = ao_evento
        self.arquivo_status = arquivo_status
        self.pasta_consultas = arquivo_status.parent / "consultas" if arquivo_status else None
        self.porta = None
        self.situacoes: dict[str, Situacao] = {
            ip: Situacao(t.nome, ip) for ip, (t, _f) in self.por_ip.items()}
        self._gravar_status()

    def _evento(self, situacao: Situacao):
        self._gravar_status()
        if self.ao_evento:
            try:
                self.ao_evento(situacao)
            except Exception:
                log.exception("erro ao avisar evento")

    def _gravar_status(self):
        if not self.arquivo_status:
            return
        try:
            self.arquivo_status.write_text(json.dumps(
                {"atualizado": agora(), "epoch": time.time(), "porta": self.porta,
                 "terminais": [asdict(s) for s in self.situacoes.values()]},
                ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError:
            pass

    def registrar_consulta(self, situacao: Situacao, codigo: str, produto, resultado: str):
        """Uma linha por consulta em consultas/AAAA-MM-DD.jsonl (o ícone da bandeja mostra ao vivo)."""
        if not self.pasta_consultas:
            return
        linha = {"hora": time.strftime("%H:%M:%S"), "terminal": situacao.nome, "ip": situacao.ip, "codigo": codigo,
                 "produto": produto.nome if produto else "", "preco": produto.preco if produto else None,
                 "resultado": resultado}
        try:
            self.pasta_consultas.mkdir(exist_ok=True)
            with open(self.pasta_consultas / f"{time.strftime('%Y-%m-%d')}.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def limpar_consultas_antigas(self, dias: int = 30):
        if not self.pasta_consultas or not self.pasta_consultas.is_dir():
            return
        limite = time.time() - dias * 86400
        for arquivo in self.pasta_consultas.glob("*.jsonl"):
            try:
                if arquivo.stat().st_mtime < limite:
                    arquivo.unlink()
            except OSError:
                pass

    async def sinal_de_vida(self, segundos: int = 30):
        """Atualiza status.json de tempos em tempos: o ícone da bandeja sabe que o servidor está no ar."""
        while True:
            self._gravar_status()
            await asyncio.sleep(segundos)

    async def atender(self, leitor: asyncio.StreamReader, escritor: asyncio.StreamWriter):
        ip, porta = escritor.get_extra_info("peername")[:2]
        cadastro = self.por_ip.get(ip)
        if cadastro and not cadastro[0].ativo:
            cadastro = None
        if cadastro is None and not self.aceitar_desconhecidos:
            log.warning("%s recusado: terminal não cadastrado", ip)
            escritor.close()
            return
        terminal, fonte = cadastro if cadastro else (Terminal(nome=ip, ip=ip), self.fonte_padrao)
        nome = terminal.nome if terminal.nome == ip else f"{terminal.nome} ({ip})"
        situacao = self.situacoes.setdefault(ip, Situacao(terminal.nome, ip))
        situacao.conectado, situacao.desde = True, agora()
        situacao.extras["cadastrado"] = cadastro is not None
        log.info("%s conectou%s", nome, "" if cadastro else " (não cadastrado: loja padrão)")
        self._evento(situacao)

        async def enviar(msg: str):
            log.info("%s <- %s", nome, msg)
            escritor.write(msg.encode(ENCODING, "replace"))
            await escritor.drain()

        try:
            await enviar(protocolo.OK)
            while True:
                try:
                    espera = situacao.extras.get("live", self.live_segundos)
                    dados = await asyncio.wait_for(leitor.read(1024), timeout=espera)
                except asyncio.TimeoutError:
                    await enviar(protocolo.LIVE_PERGUNTA)
                    continue
                if not dados:
                    break
                for msg in protocolo.separar_mensagens(dados.decode(ENCODING)):
                    log.info("%s -> %s", nome, msg)
                    await self.tratar(msg, enviar, fonte, situacao)
        except (ConnectionError, OSError) as erro:
            log.info("%s caiu: %s", nome, erro)
        finally:
            escritor.close()
            situacao.conectado = False
            log.info("%s desconectou", nome)
            self._evento(situacao)

    async def tratar(self, msg: str, enviar, fonte, situacao: Situacao):
        if msg in ("#live", "#alwayslive_ok"):
            return
        if protocolo.e_identificacao(msg):
            situacao.modelo = msg[1:].replace("|", " ")
            familia = protocolo.familia(msg)
            situacao.extras["familia"] = familia
            if familia == "gertec":
                if self.alwayslive:
                    await enviar(protocolo.ALWAYSLIVE)  # Gertec: conexão permanente
            else:
                situacao.extras["live"] = 10  # Tanca e desconhecidos: #live? a cada 10 s (manual da Tanca)
            log.info("%s identificado: %s (%s)", situacao.nome, situacao.modelo, familia)
            self._evento(situacao)
            return
        codigo = msg[1:]
        if not codigo.isdigit():
            log.warning("mensagem desconhecida: %r", msg)
            return
        produto = None
        try:
            produto = await asyncio.to_thread(fonte.buscar, codigo)
        except Exception as erro:  # banco fora do ar, senha trocada...: o cliente vê aviso, o log mostra o erro
            log.error("erro ao buscar %s: %s", codigo, erro)
            resposta, resultado = protocolo.INDISPONIVEL, f"erro: {erro}"
        else:
            if produto is None:
                resposta, resultado = protocolo.NAO_ENCONTRADO, "não cadastrado"
                log.warning("PRODUTO NÃO CADASTRADO: código %s (consultado no %s, %s)",
                            codigo, situacao.nome, situacao.ip)
            else:
                resposta = protocolo.resposta_produto(produto.nome, produto.preco, self.acento)
                resultado = "ok" if produto.preco else "não precificado"
                if not produto.preco:
                    log.warning("PRODUTO NÃO PRECIFICADO: código %s, %s (consultado no %s, %s)",
                                codigo, produto.nome, situacao.nome, situacao.ip)
        situacao.consultas += 1
        situacao.ultima_consulta = f"{agora()}  {codigo}"
        situacao.ultimo_resultado = (resposta[1:].replace("|", "  ") if resultado == "ok" else resultado)
        self.registrar_consulta(situacao, codigo, produto, resultado)
        await enviar(resposta)
        self._evento(situacao)


def montar(args) -> tuple[Servidor, str]:
    """Monta o servidor pela configuração: loja padrão + um preço por terminal cadastrado."""
    from . import cofre

    arquivo_status = cofre.pasta_dados() / "status.json"
    if args.fonte != "winthor":
        fonte = FonteTeste(args.nome, args.preco)
        return Servidor(fonte, args.live, not args.sem_alwayslive, args.acento), f"teste: {args.nome}, R$ {args.preco:.2f}"

    banco = BancoWinthor()
    filial_padrao = config.obrigatorio("FILIAL")
    padrao = FonteWinthor(filial_padrao, config.ler("NUMREGIAO"), config.ler("CODCLI_CONSUMIDOR", "1"), banco)
    por_ip = {}
    for t in terminais.carregar():
        filial = t.filial or filial_padrao
        mesma_loja = filial == filial_padrao
        regiao = t.regiao if t.regiao is not None else (padrao.regiao if mesma_loja else None)
        codcli = t.codcli if t.codcli is not None else padrao.codcli
        por_ip[t.ip] = (t, FonteWinthor(filial, regiao, codcli, banco))
        log.info("Terminal %s (%s): filial %s, região %s, consumidor %s%s", t.nome, t.ip, filial,
                 regiao or "da filial", codcli, "" if t.ativo else " [DESATIVADO]")
    aceitar = (config.ler("ACEITAR_DESCONHECIDOS", "S") or "S").upper() != "N"
    servidor = Servidor(padrao, args.live, not args.sem_alwayslive, args.acento, por_ip, aceitar,
                        arquivo_status=arquivo_status)
    return servidor, f"{padrao.descricao()}; {len(por_ip)} terminal(is) cadastrado(s)" + (
        "" if aceitar else "; não cadastrados são recusados")


async def principal(args):
    servidor, descricao = montar(args)
    servidor.porta = args.porta
    # Logo após reinstalar ou reiniciar, a porta pode ainda estar presa pelo servidor anterior: insiste em vez de
    # morrer (antes o servidor caía calado e os terminais só voltavam reiniciando à mão).
    tentativa = 0
    while True:
        try:
            srv = await asyncio.start_server(servidor.atender, args.ip, args.porta)
            break
        except OSError as erro:
            tentativa += 1
            if tentativa == 1 or tentativa % 12 == 0:
                log.warning("Porta %s ocupada (%s); tentando de novo a cada 5 s", args.porta, erro)
            await asyncio.sleep(5)
    log.info("Escutando em %s:%s (%s)", args.ip, args.porta, descricao)
    servidor.limpar_consultas_antigas()
    vida = asyncio.create_task(servidor.sinal_de_vida())
    async with srv:
        try:
            await srv.serve_forever()
        finally:
            vida.cancel()


def configurar_log(arquivo: str | None = None):
    """Na tela durante testes; em arquivo (até 5 x 1 MB) quando roda instalado, sem janela."""
    import sys
    from logging.handlers import RotatingFileHandler
    from pathlib import Path

    from . import cofre

    formato = logging.Formatter("%(asctime)s %(message)s", "%d/%m/%Y %H:%M:%S")
    raiz = logging.getLogger()
    raiz.setLevel(logging.INFO)
    if arquivo is None and getattr(sys, "frozen", False):
        arquivo = str(cofre.pasta_dados() / "buscapreco.log")
    if arquivo:
        Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
        manipulador = RotatingFileHandler(arquivo, maxBytes=1_000_000, backupCount=4, encoding="utf-8")
    else:
        manipulador = logging.StreamHandler()
    manipulador.setFormatter(formato)
    raiz.addHandler(manipulador)


def main():
    config.carregar_env()
    p = argparse.ArgumentParser(description="Servidor de consulta de preço para terminais Gertec")
    p.add_argument("--fonte", choices=["teste", "winthor"], default=config.ler("FONTE", "teste"))
    p.add_argument("--ip", default="0.0.0.0", help="IP local para escutar (padrão: todas as placas)")
    p.add_argument("--porta", type=int, default=int(config.ler("PORTA", "6500")))
    p.add_argument("--nome", default="PRODUTO DE TESTE", help="nome do produto da fonte de teste")
    p.add_argument("--preco", type=float, default=9.99, help="preço da fonte de teste")
    p.add_argument("--live", type=int, default=120, help="segundos sem conversa até perguntar #live?")
    p.add_argument("--sem-alwayslive", action="store_true", help="não pedir conexão permanente")
    p.add_argument("--acento", action="store_true", help="mandar o nome com acento (testar no visor)")
    p.add_argument("--log", help=r"arquivo de log (programa instalado: C:\ProgramData\BuscaPreco\buscapreco.log)")
    p.add_argument("--diagnostico-oracle", metavar="ARQUIVO", help="grava a versão do Oracle Client carregado e sai")
    args = p.parse_args()
    if args.diagnostico_oracle:
        from .oracle import diagnostico

        try:
            texto = diagnostico()
        except Exception as erro:
            texto = f"erro: {erro}"
        with open(args.diagnostico_oracle, "w", encoding="utf-8") as f:
            f.write(texto + "\n")
        return
    configurar_log(args.log)
    if not um_so_servidor(args.porta):
        log.info("Já existe um servidor do BuscaPreco na porta %s; este não sobe.", args.porta)
        return
    try:
        asyncio.run(principal(args))
    except KeyboardInterrupt:
        pass
    except Exception:
        log.exception("O servidor parou por erro")
        raise


def um_so_servidor(porta: int) -> bool:
    """Trava do Windows por porta: a instalação e o "Reiniciar servidor" podem pedir para ligar duas vezes."""
    import sys

    if sys.platform != "win32":
        return True
    import ctypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateMutexW.restype = ctypes.c_void_p
    global _trava
    _trava = kernel.CreateMutexW(None, False, f"Global\\BuscaPrecoServidor_{porta}")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


if __name__ == "__main__":
    main()
