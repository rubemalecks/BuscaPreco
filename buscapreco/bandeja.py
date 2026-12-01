"""Ícone do BuscaPreco na bandeja do Windows (ao lado do relógio). Abre com o login de cada usuário.

O servidor roda à parte (tarefa do Windows, sem ninguém logado). O ícone só mostra e dá atalhos:
  - verde: servidor no ar; vermelho: servidor parado (passe o mouse para ver quantos terminais estão conectados)
  - clique duplo: consultas de preço ao vivo (hora, terminal, código lido, produto, preço)
  - botão direito: Consultas, Terminais (situação ao vivo), Log, Cadastrar e testar terminais, Configurações, Reiniciar servidor
Lê C:\\ProgramData\\BuscaPreco\\status.json e buscapreco.log (o usuário comum pode ler; a senha fica no config.dat,
que só administradores abrem). Cadastrar, configurar e reiniciar abrem o assistente, que pede administrador.
"""

import ctypes
import json
import os
import queue
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from . import cofre, visual

SEGUNDOS_SEM_SINAL = 90  # o servidor atualiza status.json a cada 30 s


def ler_status() -> dict:
    try:
        return json.loads((cofre.pasta_dados() / "status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def servidor_no_ar(status: dict) -> bool:
    return bool(status) and time.time() - float(status.get("epoch", 0)) < SEGUNDOS_SEM_SINAL


def abrir_assistente(*argumentos: str) -> None:
    """Abre o assistente (pede administrador). Instalado: BuscaPrecoConfig.exe; desenvolvimento: python -m."""
    if getattr(sys, "frozen", False):
        exe, params = str(Path(sys.executable).with_name("BuscaPrecoConfig.exe")), " ".join(argumentos)
    else:
        exe = sys.executable
        params = f'-m buscapreco.assistente {" ".join(argumentos)}'
    pasta = str(Path(__file__).resolve().parent.parent) if not getattr(sys, "frozen", False) else None
    ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, pasta, 1)


class Bandeja:
    def __init__(self):
        import pystray
        from PIL import Image

        self.raiz = tk.Tk()
        self.raiz.withdraw()
        visual.aplicar_tema(self.raiz, "BuscaPreco")
        self.pedidos: queue.Queue = queue.Queue()
        self.imagens = {k: Image.open(visual.recurso(f"bandeja-{k}.png")) for k in ("ok", "erro")}
        self.janela_terminais = None
        self.janela_log = None
        self.janela_consultas = None
        self.no_ar = None
        self._lido: dict = {}  # arquivo de consultas do dia -> quantos bytes já vistos (avisos de produto sem preço ou não cadastrado)
        menu = pystray.Menu(
            pystray.MenuItem(lambda _i: self.texto_situacao(), None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Consultas de preço (ao vivo)", self.pedir("consultas"), default=True),
            pystray.MenuItem("Terminais (situação ao vivo)", self.pedir("terminais")),
            pystray.MenuItem("Ver log", self.pedir("log")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Cadastrar e testar terminais...", lambda: abrir_assistente("--terminais")),
            pystray.MenuItem("Configurações (banco, loja, terminais)...", lambda: abrir_assistente()),
            pystray.MenuItem("Reiniciar servidor", lambda: abrir_assistente("--reiniciar")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Fechar este ícone (o servidor continua)", self.pedir("sair")),
        )
        self.icone = pystray.Icon("BuscaPreco", self.imagens["erro"], "BuscaPreco", menu)

    def pedir(self, o_que: str):
        return lambda *_a: self.pedidos.put(o_que)

    def texto_situacao(self) -> str:
        status = ler_status()
        if not servidor_no_ar(status):
            return "Servidor parado"
        terminais = status.get("terminais", [])
        conectados = sum(1 for t in terminais if t.get("conectado"))
        return f"Servidor no ar · {conectados} de {len(terminais)} terminais conectados"

    def vigiar(self):
        """A cada 5 s: cor do ícone e texto ao passar o mouse; avisa quando o servidor para ou volta."""
        status = ler_status()
        no_ar = servidor_no_ar(status)
        if no_ar != self.no_ar:
            self.icone.icon = self.imagens["ok" if no_ar else "erro"]
            if self.no_ar is not None:
                self.icone.notify("O servidor voltou a funcionar." if no_ar else
                                  "O servidor parou. Os terminais não consultam preço até ele voltar.", "BuscaPreco")
            self.no_ar = no_ar
        self.avisar_consultas()
        texto = self.texto_situacao()
        self.icone.title = f"BuscaPreco: {texto}"
        if texto != getattr(self, "_texto_menu", None):
            # no Windows o pystray monta o menu uma vez só: sem isso a 1ª linha fica com a situação da abertura
            self._texto_menu = texto
            try:
                self.icone.update_menu()
            except Exception:
                pass
        self.raiz.after(5000, self.vigiar)

    def avisar_consultas(self):
        """Notificação do Windows quando um terminal consulta produto sem preço ou código não cadastrado.

        Lê só o que entrou no arquivo de consultas do dia desde a última olhada (ao abrir o ícone começa do fim:
        não avisa de novo o que já tinha acontecido)."""
        arquivo = cofre.pasta_dados() / "consultas" / f"{time.strftime('%Y-%m-%d')}.jsonl"
        try:
            tamanho = arquivo.stat().st_size
        except OSError:
            return
        anterior = self._lido.get(arquivo)
        self._lido = {arquivo: tamanho}
        if anterior is None or tamanho <= anterior:
            return
        with open(arquivo, "rb") as f:
            f.seek(anterior)
            novas = f.read(tamanho - anterior).decode("utf-8", errors="replace").splitlines()
        avisos = []
        for texto in novas:
            try:
                linha = json.loads(texto)
            except ValueError:
                continue
            if linha.get("resultado") in ("não precificado", "não cadastrado"):
                avisos.append(linha)
        if not avisos:
            return
        # o ícone mostra uma notificação por vez (a seguinte substitui a anterior): tudo vai numa só
        if len(avisos) == 1:
            l = avisos[0]
            onde = f"{l.get('terminal', '')} às {l.get('hora', '')}"
            if l.get("resultado") == "não cadastrado":
                titulo = "Produto não cadastrado"
                mensagem = f"Código {l.get('codigo', '')}\nNão está cadastrado no WinThor · {onde}"
            else:
                titulo = "Produto não precificado"
                mensagem = f"Código {l.get('codigo', '')}\n{l.get('produto', '')}\nNão está precificado · {onde}"
        else:
            sem_preco = sum(1 for l in avisos if l.get("resultado") == "não precificado")
            sem_cadastro = len(avisos) - sem_preco
            partes = ([f"{sem_preco} " + ("produto não precificado" if sem_preco == 1 else "produtos não precificados")]
                      if sem_preco else []) + \
                     ([f"{sem_cadastro} " + ("produto não cadastrado" if sem_cadastro == 1 else "produtos não cadastrados")]
                      if sem_cadastro else [])
            titulo = " e ".join(partes)
            mensagem = "\n".join(
                f"{l.get('codigo', '')}  " + (l.get("produto", "") if l.get("resultado") == "não precificado"
                                              else "NÃO CADASTRADO") for l in avisos[-4:])
            if len(avisos) > 4:
                mensagem += f"\n... e mais {len(avisos) - 4}"
        try:
            self.icone.notify(mensagem, titulo)
        except Exception:
            pass

    def atender_pedidos(self):
        while not self.pedidos.empty():
            o_que = self.pedidos.get()
            if o_que == "terminais":
                self.mostrar_terminais()
            elif o_que == "consultas":
                self.mostrar_consultas()
            elif o_que == "log":
                self.mostrar_log()
            elif o_que == "sair":
                self.icone.stop()
                self.raiz.destroy()
                return
        self.raiz.after(200, self.atender_pedidos)

    # ------------------------------------------------------------------ janelas
    def _janela(self, titulo: str, tamanho: str) -> tk.Toplevel:
        janela = tk.Toplevel(self.raiz)
        janela.title(f"BuscaPreco: {titulo}")
        janela.geometry(tamanho)
        try:
            janela.iconbitmap(str(visual.recurso("icone.ico")))
        except tk.TclError:
            pass
        return janela

    def mostrar_terminais(self):
        if self.janela_terminais and self.janela_terminais.winfo_exists():
            self.janela_terminais.deiconify()
            self.janela_terminais.lift()
            return
        janela = self.janela_terminais = self._janela("terminais", "900x420")
        corpo = ttk.Frame(janela, padding=18)
        corpo.pack(fill="both", expand=True)
        situacao = ttk.Label(corpo, style="Grande.TLabel")
        situacao.pack(anchor="w")
        colunas = (("nome", "Nome", 140), ("ip", "IP", 110), ("estado", "Situação", 190), ("modelo", "Modelo", 130),
                   ("qt", "Consultas", 80), ("ultima", "Última consulta", 300))
        arvore = ttk.Treeview(corpo, columns=[c for c, _t, _l in colunas], show="headings", height=8)
        for c, titulo, largura in colunas:
            arvore.heading(c, text=titulo)
            arvore.column(c, width=largura, stretch=c == "ultima", anchor="center" if c == "qt" else "w")
        arvore.pack(fill="both", expand=True, pady=10)
        arvore.tag_configure("fora", foreground="#8A94A3")
        botoes = ttk.Frame(corpo)
        botoes.pack(fill="x")
        ttk.Button(botoes, text="Cadastrar e testar terminais...", style="Accent.TButton",
                   command=lambda: abrir_assistente("--terminais")).pack(side="left")
        visual.credito(botoes).pack(side="right")
        ttk.Label(botoes, style="Sub.TLabel", text="Atualiza sozinho a cada 2 segundos.").pack(side="right", padx=16)

        def atualizar():
            if not janela.winfo_exists():
                return
            status = ler_status()
            situacao.configure(text=self.texto_situacao() + (f"  ·  porta {status.get('porta')}" if status.get("porta") else ""))
            arvore.delete(*arvore.get_children())
            for t in sorted(status.get("terminais", []), key=lambda t: (not t.get("conectado"), t.get("nome", ""))):
                ultima = f"{t.get('ultima_consulta', '')}  →  {t.get('ultimo_resultado', '')}" if t.get("consultas") else ""
                cadastrado = t.get("extras", {}).get("cadastrado", True)
                estado = ("conectado" if t.get("conectado") else "desconectado") + ("" if cadastrado else " · fora da lista")
                arvore.insert("", "end", tags=() if cadastrado else ("fora",), values=(
                    t.get("nome", ""), t.get("ip", ""), estado, t.get("modelo", ""), t.get("consultas", 0), ultima))
            janela.after(2000, atualizar)

        atualizar()

    def mostrar_consultas(self):
        if self.janela_consultas and self.janela_consultas.winfo_exists():
            self.janela_consultas.deiconify()
            self.janela_consultas.lift()
            return
        janela = self.janela_consultas = self._janela("consultas de preço", "1000x560")
        corpo = ttk.Frame(janela, padding=18)
        corpo.pack(fill="both", expand=True)
        pasta = cofre.pasta_dados() / "consultas"
        topo = ttk.Frame(corpo)
        topo.pack(fill="x")
        ttk.Label(topo, text="Consultas de preço", style="Grande.TLabel").pack(side="left")
        ttk.Label(topo, text="Dia:").pack(side="left", padx=(24, 6))
        dias = sorted((a.stem for a in pasta.glob("*.jsonl")), reverse=True) if pasta.is_dir() else []
        hoje = time.strftime("%Y-%m-%d")
        if hoje not in dias:
            dias.insert(0, hoje)
        cb_dia = ttk.Combobox(topo, state="readonly", width=12, values=dias)
        cb_dia.set(hoje)
        cb_dia.pack(side="left")
        ttk.Label(topo, text="Terminal:").pack(side="left", padx=(18, 6))
        cb_terminal = ttk.Combobox(topo, state="readonly", width=24, values=["Todos"])
        cb_terminal.set("Todos")
        cb_terminal.pack(side="left")
        resumo = ttk.Label(corpo, style="Sub.TLabel")
        resumo.pack(anchor="w", pady=(6, 6))
        colunas = (("hora", "Hora", 80), ("terminal", "Terminal", 150), ("codigo", "Código lido", 140),
                   ("produto", "Produto", 330), ("preco", "Preço", 100), ("resultado", "Resultado", 130))
        quadro = ttk.Frame(corpo)
        quadro.pack(fill="both", expand=True)
        arvore = ttk.Treeview(quadro, columns=[c for c, _t, _l in colunas], show="headings")
        for c, titulo, largura in colunas:
            arvore.heading(c, text=titulo)
            arvore.column(c, width=largura, stretch=c == "produto", anchor="e" if c == "preco" else "w")
        barra = ttk.Scrollbar(quadro, orient="vertical", command=arvore.yview)
        arvore.configure(yscrollcommand=barra.set)
        arvore.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        arvore.tag_configure("nao", foreground="#B00020")
        ttk.Label(corpo, style="Sub.TLabel", text=(
            "Mais recentes no topo; atualiza sozinho a cada 2 segundos. Guardadas por 30 dias em "
            f"{pasta}.")).pack(side="left", pady=(8, 0))
        visual.credito(corpo).pack(side="right", pady=(8, 0))
        estado = {"chave": None}

        def preco_txt(v):
            return "" if v in (None, "") else f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")

        def atualizar(forcar=False):
            if not janela.winfo_exists():
                return
            arquivo = pasta / f"{cb_dia.get()}.jsonl"
            try:
                tamanho = arquivo.stat().st_size
            except OSError:
                tamanho = 0
            chave = (cb_dia.get(), cb_terminal.get(), tamanho)
            if forcar or chave != estado["chave"]:
                estado["chave"] = chave
                linhas = []
                if tamanho:
                    for texto in arquivo.read_text(encoding="utf-8", errors="replace").splitlines():
                        try:
                            linhas.append(json.loads(texto))
                        except ValueError:
                            pass
                nomes = sorted({l.get("terminal", "") for l in linhas})
                cb_terminal.configure(values=["Todos"] + nomes)
                filtro = cb_terminal.get()
                vistas = [l for l in linhas if filtro == "Todos" or l.get("terminal") == filtro]
                nao = sum(1 for l in vistas if l.get("resultado") == "não cadastrado")
                sem = sum(1 for l in vistas if l.get("resultado") == "não precificado")
                resumo.configure(text=f"{len(vistas)} consulta(s)" + (f" · {nao} código(s) não cadastrado(s)" if nao else "")
                                 + (f" · {sem} produto(s) sem preço" if sem else "")
                                 + (f" · {len(nomes)} terminal(is)" if filtro == "Todos" else f" · terminal {filtro}"))
                arvore.delete(*arvore.get_children())
                for l in reversed(vistas[-1000:]):
                    resultado = {"ok": "encontrado"}.get(l.get("resultado"), l.get("resultado", ""))
                    arvore.insert("", "end", tags=("nao",) if resultado != "encontrado" else (), values=(
                        l.get("hora", ""), l.get("terminal", ""), l.get("codigo", ""), l.get("produto", ""),
                        preco_txt(l.get("preco")), resultado))
            janela.after(2000, atualizar)

        cb_dia.bind("<<ComboboxSelected>>", lambda _e: atualizar(True))
        cb_terminal.bind("<<ComboboxSelected>>", lambda _e: atualizar(True))
        atualizar()

    def mostrar_log(self):
        if self.janela_log and self.janela_log.winfo_exists():
            self.janela_log.deiconify()
            self.janela_log.lift()
            return
        janela = self.janela_log = self._janela("log", "960x560")
        corpo = ttk.Frame(janela, padding=18)
        corpo.pack(fill="both", expand=True)
        arquivo = cofre.pasta_dados() / "buscapreco.log"
        topo = ttk.Frame(corpo)
        topo.pack(fill="x")
        ttk.Label(topo, text="Log do servidor", style="Grande.TLabel").pack(side="left")
        ttk.Button(topo, text="Abrir pasta", command=lambda: os.startfile(arquivo.parent)).pack(side="right")
        ttk.Label(corpo, text=f"{arquivo}  ·  últimas 400 linhas, atualiza a cada 2 segundos  ·  "
                  "-> o terminal mandou  ·  <- o servidor respondeu", style="Sub.TLabel").pack(anchor="w", pady=(2, 8))
        texto = visual.caixa_texto(corpo, 20)
        texto.pack(fill="both", expand=True)
        ultimo = {"tamanho": -1}

        def atualizar():
            if not janela.winfo_exists():
                return
            try:
                tamanho = arquivo.stat().st_size
                if tamanho != ultimo["tamanho"]:
                    ultimo["tamanho"] = tamanho
                    linhas = arquivo.read_text(encoding="utf-8", errors="replace").splitlines()[-400:]
                    no_fim = texto.yview()[1] > 0.98
                    texto.configure(state="normal")
                    texto.delete("1.0", "end")
                    for linha in linhas:
                        tag = "erro" if (" erro " in linha or "caiu" in linha) else ("ok" if " <- #" in linha and "|" in linha else "")
                        texto.insert("end", linha + "\n", tag)
                    texto.configure(state="disabled")
                    if no_fim:
                        texto.see("end")
            except OSError as erro:
                texto.configure(state="normal")
                texto.delete("1.0", "end")
                texto.insert("end", f"Não consegui ler o log: {erro}", "erro")
                texto.configure(state="disabled")
            janela.after(2000, atualizar)

        atualizar()

    def rodar(self):
        self.icone.run_detached()
        self.raiz.after(200, self.atender_pedidos)
        self.raiz.after(500, self.vigiar)
        self.raiz.mainloop()


def uma_so_vez() -> bool:
    """Um ícone por usuário logado."""
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\BuscaPrecoBandeja")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def main():
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    if not uma_so_vez():
        return
    Bandeja().rodar()


if __name__ == "__main__":
    main()
