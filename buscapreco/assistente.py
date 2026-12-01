"""Assistente de configuração (janela), aberto no fim da instalação ou pelo atalho "Configurar BuscaPreco".

Passo 1 Banco: conexão (tnsnames.ora ou digitada), usuário de leitura e senha; testa na hora.
Passo 2 Loja: filial, região de preço, cliente consumidor final; testa um preço.
Passo 3 Terminal: mostra IP e porta para pôr no terminal e espera ele conectar e consultar.
Passo 4 Concluir: grava tudo criptografado (cofre.py) e inicia o servidor.
"""

import asyncio
import copy
import json
import logging
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import cofre, config, visual
from . import terminais as cadastro
from .terminais import Situacao, Terminal
from .tns import ler_tnsnames, procurar_tnsnames, resumo
from .verificacoes import Banco, ip_deste_pc, porta_livre

TAREFA = "BuscaPreco"  # tarefa do Windows que roda o servidor ao ligar o computador (criada pelo instalador)
SEM_JANELA = 0x08000000


def rodar_oculto(*comando: str) -> subprocess.CompletedProcess:
    return subprocess.run(comando, capture_output=True, text=True, creationflags=SEM_JANELA)


class FontePeloBanco:
    """Fonte do teste do terminal: usa a conexão já testada no passo 1."""

    def __init__(self, banco: Banco, filial: str, regiao: int, codcli: int):
        self.banco, self.filial, self.regiao, self.codcli = banco, filial, regiao, codcli
        self.trava = threading.Lock()

    def buscar(self, codigo: str):
        from .fontes import Produto

        with self.trava:
            r = self.banco.preco(self.filial, self.regiao, self.codcli, codigo)
        return Produto(r[0], r[1]) if r else None


class LogParaFila(logging.Handler):
    def __init__(self, fila: queue.Queue):
        super().__init__()
        self.fila = fila

    def emit(self, registro):
        self.fila.put(registro.getMessage())


class Assistente:
    def __init__(self, raiz: tk.Tk, pagina: str | None = None):
        self.raiz = raiz
        visual.aplicar_tema(raiz, "BuscaPreco: configuração")
        raiz.geometry("900x640")
        raiz.minsize(860, 600)

        self.salvo = self._ler_config_atual()
        self.banco: Banco | None = None
        self.conexoes: dict[str, str] = {}
        self.fila: queue.Queue = queue.Queue()      # log do servidor de teste do terminal
        self.retornos: queue.Queue = queue.Queue()  # resultados de trabalhos em segundo plano
        self.servidor_teste = None
        self.terminal_testado = False
        self.eventos: queue.Queue = queue.Queue()   # situação dos terminais no teste
        self.servidor_obj = None
        self.situacoes: dict[str, Situacao] = {}
        try:
            self.terminais: list[Terminal] = [Terminal.de_dict(d) for d in json.loads(self.salvo.get("TERMINAIS") or "[]")]
        except (ValueError, KeyError):
            self.terminais = []

        self.cabecalho = visual.Cabecalho(raiz, ["Banco", "Loja", "Terminais", "Concluir"])
        rodape = ttk.Frame(raiz, padding=(22, 12))
        rodape.pack(side="bottom", fill="x")  # fixo na base: o conteúdo não empurra os botões para fora
        ttk.Separator(raiz).pack(side="bottom", fill="x")
        self.titulo = ttk.Label(raiz, style="Titulo.TLabel")
        self.titulo.pack(anchor="w", padx=22, pady=(16, 8))
        self.area = ttk.Frame(raiz)
        self.area.pack(fill="both", expand=True, padx=22, pady=(0, 12))
        ttk.Button(rodape, text="Cancelar", command=self.cancelar).pack(side="left")
        visual.credito(rodape).pack(side="left", padx=16)
        self.bt_avancar = ttk.Button(rodape, text="Avançar", style="Accent.TButton", command=self.avancar)
        self.bt_avancar.pack(side="right")
        self.bt_voltar = ttk.Button(rodape, text="Voltar", command=self.voltar)
        self.bt_voltar.pack(side="right", padx=8)

        self.passos = [self.passo_banco, self.passo_loja, self.passo_terminal, self.passo_concluir]
        self.atual = 0
        raiz.protocol("WM_DELETE_WINDOW", self.cancelar)
        raiz.after(200, self.ler_fila)
        if pagina == "terminais" and self.salvo.get("ORACLE_DSN"):
            self._abrir_nos_terminais()
        else:
            self.mostrar()

    def _abrir_nos_terminais(self):
        """Atalho do ícone da bandeja: conecta com a configuração salva e abre direto na lista de terminais."""
        self.titulo.configure(text="Terminais de consulta")
        self.cabecalho.marcar(2)
        ttk.Label(self.area, text="Conectando ao banco com a configuração salva...").pack(anchor="w")
        self.bt_avancar.state(["disabled"])
        self.bt_voltar.state(["disabled"])
        s = self.salvo
        self.banco = Banco(s["ORACLE_DSN"], s.get("ORACLE_USUARIO", ""), s.get("ORACLE_SENHA", ""), s.get("ORACLE_ESQUEMA", ""))

        def trabalho():
            self.banco.conectar()
            return self.banco.filiais()

        def fim(filiais, erro):
            if erro:
                messagebox.showerror("Banco", f"Não conectou com a configuração salva:\n{erro}\n\nConfira o banco no passo 1.")
                self.atual = 0
                self.mostrar()
                return
            self.filiais = {f"{c} - {n}": c for c, n in filiais}
            try:
                self.loja_escolhida = (s["FILIAL"], int(s["NUMREGIAO"]), int(s.get("CODCLI_CONSUMIDOR") or 1))
            except (KeyError, ValueError):
                self.atual = 1
                self.mostrar()
                return
            self.porta_escolhida = int(s.get("PORTA") or 6500)
            self.atual = 2
            self.mostrar()

        self.em_segundo_plano(trabalho, fim)

    # ---------------------------------------------------------------- utilidades
    def _ler_config_atual(self) -> dict:
        try:
            return cofre.ler()
        except OSError:
            return {}

    def limpar(self):
        for filho in self.area.winfo_children():
            filho.destroy()

    def caixa_log(self, altura=9) -> tk.Text:
        texto = visual.caixa_texto(self.area, altura)
        texto.pack(fill="x", pady=(10, 0))
        self.log_atual = texto
        return texto

    def escrever(self, linha: str, tag: str = ""):
        texto = getattr(self, "log_atual", None)
        if not texto or not texto.winfo_exists():
            return
        texto.configure(state="normal")
        texto.insert("end", linha + "\n", tag)
        texto.see("end")
        texto.configure(state="disabled")

    def em_segundo_plano(self, trabalho, ao_terminar):
        """Roda trabalho() fora da janela (o banco pode demorar) e chama ao_terminar(resultado, erro)."""
        def rodar():
            try:
                resultado, erro = trabalho(), None
            except BaseException as e:
                resultado, erro = None, e
            self.retornos.put((ao_terminar, resultado, erro))  # a janela chama ao_terminar (tkinter só na linha principal)
        threading.Thread(target=rodar, daemon=True).start()

    def ler_fila(self):
        while not self.retornos.empty():
            ao_terminar, resultado, erro = self.retornos.get()
            ao_terminar(resultado, erro)
        while not self.eventos.empty():
            self._evento_terminal(self.eventos.get())
        while not self.fila.empty():
            msg = self.fila.get()
            respondeu = " <- #" in msg and ("|" in msg or "#nfound" in msg)
            self.escrever(msg, "ok" if respondeu else "")
        self.raiz.after(200, self.ler_fila)

    # ---------------------------------------------------------------- navegação
    def mostrar(self):
        self.limpar()
        self.bt_voltar.state(["!disabled"] if self.atual > 0 else ["disabled"])
        self.bt_avancar.configure(text="Avançar")
        self.cabecalho.marcar(self.atual)
        self.passos[self.atual]()

    def avancar(self):
        try:
            if self.atual == 1:
                self.loja_escolhida = self._loja()
            if self.atual == 2:
                self.porta_escolhida = int(self.e_porta_term.get())
                self.aceitar_desconhecidos = self.var_desconhecidos.get()
        except ValueError as erro:
            messagebox.showwarning("Atenção", str(erro))
            return
        if self.atual == 2:
            self.parar_teste_terminal()
            if not self.terminal_testado and not messagebox.askyesno(
                    "Terminal", "Nenhum terminal consultou preço neste teste.\n\nContinuar assim mesmo? "
                    "(dá para testar depois, com o servidor já rodando)"):
                return
        if self.atual < len(self.passos) - 1:
            self.atual += 1
            self.mostrar()

    def voltar(self):
        if self.atual == 2:
            self.parar_teste_terminal()
        if self.atual > 0:
            self.atual -= 1
            self.mostrar()

    def cancelar(self):
        if messagebox.askyesno("Sair", "Sair sem gravar a configuração?"):
            self.parar_teste_terminal()
            if self.banco:
                self.banco.fechar()
            self.raiz.destroy()

    # ---------------------------------------------------------------- passo 1
    def passo_banco(self):
        self.titulo.configure(text="Banco de dados do WinThor")
        ttk.Label(self.area, wraplength=840, text=(
            "Conexão com o banco do WinThor e um usuário só de leitura. O teste confere a conexão, as tabelas do "
            "WinThor e a permissão na função de preço.")).pack(anchor="w")

        quadro = ttk.LabelFrame(self.area, text="Conexão", padding=(8, 2, 8, 8))
        quadro.pack(fill="x", pady=8)
        self.modo_conexao = tk.StringVar(value="tns")
        ttk.Radiobutton(quadro, text="Do tnsnames.ora", value="tns", variable=self.modo_conexao,
                        command=self._modo_conexao).grid(row=0, column=0, sticky="w", pady=4)
        linha_tns = ttk.Frame(quadro)
        linha_tns.grid(row=0, column=1, sticky="we", padx=6)
        self.cb_tns = ttk.Combobox(linha_tns, state="readonly", width=50)
        self.cb_tns.pack(side="left")
        ttk.Button(linha_tns, text="Importar outro...", command=self._importar_tns).pack(side="left", padx=8)
        ttk.Radiobutton(quadro, text="Digitar", value="manual", variable=self.modo_conexao,
                        command=self._modo_conexao).grid(row=1, column=0, sticky="w", pady=4)
        linha_manual = ttk.Frame(quadro)
        linha_manual.grid(row=1, column=1, sticky="we", padx=6)
        self.e_host, self.e_porta, self.e_servico = (ttk.Entry(linha_manual, width=20), ttk.Entry(linha_manual, width=6),
                                                     ttk.Entry(linha_manual, width=16))
        for rotulo, campo in (("Servidor", self.e_host), ("Porta", self.e_porta), ("Serviço", self.e_servico)):
            ttk.Label(linha_manual, text=rotulo, style="Sub.TLabel").pack(side="left", padx=(0 if rotulo == "Servidor" else 12, 6))
            campo.pack(side="left")
        self.e_porta.insert(0, "1521")

        acesso = ttk.LabelFrame(self.area, text="Usuário de leitura", padding=(8, 2, 8, 8))
        acesso.pack(fill="x")
        ttk.Label(acesso, text="Usuário:").grid(row=0, column=0, sticky="e", padx=6, pady=4)
        self.e_usuario = ttk.Entry(acesso, width=24)
        self.e_usuario.grid(row=0, column=1, sticky="w", padx=6)
        ttk.Label(acesso, text="Senha:").grid(row=0, column=2, sticky="e", padx=6)
        self.e_senha = ttk.Entry(acesso, width=24, show="•")
        self.e_senha.grid(row=0, column=3, sticky="w", padx=6)
        ttk.Label(acesso, text="Dono das tabelas (vazio = descobrir):").grid(row=1, column=0, columnspan=2, sticky="e", padx=6, pady=(0, 6))
        self.e_esquema = ttk.Entry(acesso, width=24)
        self.e_esquema.grid(row=1, column=2, columnspan=2, sticky="w", padx=6, pady=(0, 6))

        botoes = ttk.Frame(self.area)
        botoes.pack(fill="x", pady=(8, 0))
        self.bt_testar = ttk.Button(botoes, style="Accent.TButton", text="Testar conexão", command=self._testar_banco)
        self.bt_testar.pack(side="left")
        self.bt_copiar = ttk.Button(botoes, text="Copiar comando de permissão", command=self._copiar_permissao)
        self.caixa_log(8)

        for arquivo in procurar_tnsnames():
            self._carregar_tns(arquivo)
        self.e_usuario.insert(0, self.salvo.get("ORACLE_USUARIO", ""))
        self.e_senha.insert(0, self.salvo.get("ORACLE_SENHA", ""))
        self.e_esquema.insert(0, self.salvo.get("ORACLE_ESQUEMA", ""))
        dsn_salvo = self.salvo.get("ORACLE_DSN", "")
        if dsn_salvo:
            rotulo = next((r for r, d in self.conexoes.items() if d == dsn_salvo), None)
            if rotulo:
                self.cb_tns.set(rotulo)
            elif "(" not in dsn_salvo:
                self.modo_conexao.set("manual")
                host_porta, _, servico = dsn_salvo.partition("/")
                host, _, porta = host_porta.partition(":")
                self.e_host.insert(0, host)
                self.e_porta.delete(0, "end")
                self.e_porta.insert(0, porta or "1521")
                self.e_servico.insert(0, servico)
            else:
                self.conexoes["Configuração atual"] = dsn_salvo
                self._atualizar_tns("Configuração atual")
        if not self.conexoes:
            self.modo_conexao.set("manual")
        self._modo_conexao()
        self.bt_avancar.state(["!disabled"] if self.banco and self.banco.conexao else ["disabled"])

    def _carregar_tns(self, arquivo: Path, escolher: str | None = None):
        try:
            conexoes = ler_tnsnames(Path(arquivo).read_text(encoding="latin-1"))
        except OSError as erro:
            messagebox.showerror("tnsnames.ora", f"Não consegui ler {arquivo}:\n{erro}")
            return
        primeiro = None
        for alias, descricao in sorted(conexoes.items()):
            rotulo = f"{alias}   ({resumo(descricao)})"
            self.conexoes[rotulo] = descricao
            primeiro = primeiro or rotulo
        self._atualizar_tns(escolher or (primeiro if not self.cb_tns.get() else None))
        return len(conexoes)

    def _atualizar_tns(self, escolher: str | None):
        self.cb_tns.configure(values=list(self.conexoes))
        if escolher:
            self.cb_tns.set(escolher)

    def _importar_tns(self):
        arquivo = filedialog.askopenfilename(title="Escolha o tnsnames.ora",
                                             filetypes=[("tnsnames.ora", "*.ora"), ("Todos os arquivos", "*.*")])
        if arquivo:
            antes = set(self.conexoes)
            n = self._carregar_tns(Path(arquivo))
            novos = [r for r in self.conexoes if r not in antes]
            if novos:
                self.cb_tns.set(novos[0])
            self.modo_conexao.set("tns")
            self._modo_conexao()
            if n and n > 1:
                messagebox.showinfo("tnsnames.ora", f"O arquivo tem {n} conexões. Escolha na lista qual usar.")

    def _modo_conexao(self):
        tns = self.modo_conexao.get() == "tns"
        self.cb_tns.state(["!disabled", "readonly"] if tns else ["disabled"])
        for e in (self.e_host, self.e_porta, self.e_servico):
            e.state(["disabled"] if tns else ["!disabled"])

    def _dsn(self) -> tuple[str, str]:
        if self.modo_conexao.get() == "tns":
            rotulo = self.cb_tns.get()
            if not rotulo:
                raise ValueError("Escolha uma conexão da lista.")
            return self.conexoes[rotulo], rotulo
        host, porta, servico = self.e_host.get().strip(), self.e_porta.get().strip() or "1521", self.e_servico.get().strip()
        if not host or not servico:
            raise ValueError("Informe servidor e serviço.")
        return f"{host}:{porta}/{servico}", f"{host}:{porta}/{servico}"

    def _testar_banco(self):
        try:
            dsn, rotulo = self._dsn()
        except ValueError as erro:
            messagebox.showwarning("Conexão", str(erro))
            return
        usuario, senha = self.e_usuario.get().strip(), self.e_senha.get()
        if not usuario or not senha:
            messagebox.showwarning("Usuário", "Informe usuário e senha.")
            return
        if self.banco:
            self.banco.fechar()
        self.banco = Banco(dsn, usuario, senha, self.e_esquema.get().strip())
        self.bt_testar.state(["disabled"])
        self.bt_avancar.state(["disabled"])
        self.bt_copiar.pack_forget()
        self.escrever(f"Testando {usuario} em {rotulo}...")

        def trabalho():
            self.banco.conectar()
            return self.banco.tem_funcao_preco()

        def fim(tem_funcao, erro):
            self.bt_testar.state(["!disabled"])
            if erro:
                self.escrever(f"✗ Não conectou: {erro}", "erro")
                self.banco.conexao = None
                return
            self.escrever(f"✓ Conectou: {self.banco.versao}", "ok")
            self.escrever(f"✓ Tabelas do WinThor no esquema {self.banco.dono}", "ok")
            if tem_funcao:
                self.escrever("✓ Permissão na função de preço do WinThor (BUSCAPRECOS)", "ok")
                self.bt_avancar.state(["!disabled"])
            else:
                self.escrever("✗ Falta permissão na função de preço do WinThor. Peça ao responsável pelo banco "
                              f"(logado como {self.banco.dono} ou administrador) para rodar:", "erro")
                self.escrever("    " + self.banco.comando_permissao())
                self.escrever("Depois clique em Testar conexão de novo.")
                self.bt_copiar.pack(side="left", padx=8)

        self.em_segundo_plano(trabalho, fim)

    def _copiar_permissao(self):
        self.raiz.clipboard_clear()
        self.raiz.clipboard_append(self.banco.comando_permissao())
        messagebox.showinfo("Copiado", "Comando copiado. Cole no SQL do banco e execute.")

    # ---------------------------------------------------------------- passo 2
    def passo_loja(self):
        self.titulo.configure(text="Loja")
        ttk.Label(self.area, wraplength=840, text=(
            "O terminal mostra o preço do caixa: o da região de preço da loja, para o cliente consumidor final, "
            "com oferta, preço fixo (357) e desconto (561) que o WinThor aplicar.")).pack(anchor="w")
        quadro = ttk.Frame(self.area)
        quadro.pack(fill="x", pady=10)
        ttk.Label(quadro, text="Filial da loja:").grid(row=0, column=0, sticky="e", padx=6, pady=4)
        self.cb_filial = ttk.Combobox(quadro, state="readonly", width=60)
        self.cb_filial.grid(row=0, column=1, columnspan=2, sticky="w", padx=6)
        self.cb_filial.bind("<<ComboboxSelected>>", lambda _e: self._sugerir_loja())
        ttk.Label(quadro, text="Região de preço:").grid(row=1, column=0, sticky="e", padx=6, pady=4)
        self.e_regiao = ttk.Entry(quadro, width=8)
        self.e_regiao.grid(row=1, column=1, sticky="w", padx=6)
        self.l_regiao = ttk.Label(quadro, foreground="#555")
        self.l_regiao.grid(row=1, column=2, sticky="w")
        ttk.Label(quadro, text="Cliente consumidor final:").grid(row=2, column=0, sticky="e", padx=6, pady=4)
        self.e_codcli = ttk.Entry(quadro, width=8)
        self.e_codcli.grid(row=2, column=1, sticky="w", padx=6)
        self.l_codcli = ttk.Label(quadro, foreground="#555")
        self.l_codcli.grid(row=2, column=2, sticky="w")

        teste = ttk.LabelFrame(self.area, text="Testar um preço")
        teste.pack(fill="x", pady=6)
        ttk.Label(teste, text="Código de barras:").pack(side="left", padx=6, pady=8)
        self.e_codigo = ttk.Entry(teste, width=20)
        self.e_codigo.pack(side="left")
        self.e_codigo.bind("<Return>", lambda _e: self._testar_preco())
        ttk.Button(teste, style="Accent.TButton", text="Consultar", command=self._testar_preco).pack(side="left", padx=8)
        self.caixa_log(8)

        filiais = self.banco.filiais()
        self.filiais = {f"{c} - {n}": c for c, n in filiais}
        self.cb_filial.configure(values=list(self.filiais))
        salva = self.salvo.get("FILIAL")
        escolha = next((r for r, c in self.filiais.items() if c == salva), None) or (list(self.filiais)[0] if self.filiais else None)
        if escolha:
            self.cb_filial.set(escolha)
            self._sugerir_loja(manter_salvo=True)

    def _sugerir_loja(self, manter_salvo=False):
        filial = self.filiais[self.cb_filial.get()]
        mesma = manter_salvo and self.salvo.get("FILIAL") == filial
        regiao = self.salvo.get("NUMREGIAO") if mesma else None
        regiao = regiao or self.banco.regiao(filial)
        self.e_regiao.delete(0, "end")
        self.e_regiao.insert(0, str(regiao or ""))
        self.l_regiao.configure(text="(a dos caixas e cupons da filial)" if regiao else "(não achei: informe a região do caixa)")
        sugestao = self.banco.consumidor(filial)
        codcli = self.salvo.get("CODCLI_CONSUMIDOR") if mesma else None
        codcli = codcli or (sugestao[0] if sugestao else "")
        self.e_codcli.delete(0, "end")
        self.e_codcli.insert(0, str(codcli))
        self.l_codcli.configure(text=f"(mais usado nos cupons: {sugestao[0]} - {sugestao[1]})" if sugestao
                                else "(sem cupons recentes: informe o código do consumidor final)")

    def _loja(self) -> tuple[str, int, int]:
        filial = self.filiais.get(self.cb_filial.get())
        if not filial:
            raise ValueError("Escolha a filial.")
        try:
            return filial, int(self.e_regiao.get()), int(self.e_codcli.get())
        except ValueError:
            raise ValueError("Região de preço e cliente consumidor final têm de ser números.") from None

    def _testar_preco(self):
        codigo = self.e_codigo.get().strip()
        if not codigo.isdigit():
            messagebox.showwarning("Código", "Digite ou leia um código de barras (só números).")
            return
        try:
            filial, regiao, codcli = self._loja()
            r = self.banco.preco(filial, regiao, codcli, codigo)
        except Exception as erro:
            self.escrever(f"✗ {codigo}: {erro}", "erro")
            return
        if r is None:
            self.escrever(f"{codigo}: produto não cadastrado nesta filial")
        else:
            nome, preco = r
            texto = f"R$ {preco:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if preco else "PRODUTO NÃO PRECIFICADO"
            self.escrever(f"✓ {codigo}: {nome}  →  {texto}", "ok")
        self.e_codigo.delete(0, "end")

    # ---------------------------------------------------------------- passo 3
    def passo_terminal(self):
        self.titulo.configure(text="Terminais de consulta")
        ip = ip_deste_pc(self._host_banco())
        self.ip = ip
        topo = ttk.Frame(self.area)
        topo.pack(fill="x")
        ttk.Label(topo, text=f"Em cada terminal, configure:  IP do servidor  {ip}    Porta ", style="Grande.TLabel").pack(side="left")
        self.e_porta_term = ttk.Entry(topo, width=7, font=("Segoe UI", 12))
        self.e_porta_term.insert(0, str(getattr(self, "porta_escolhida", None) or self.salvo.get("PORTA") or 6500))
        self.e_porta_term.pack(side="left")
        ttk.Label(self.area, wraplength=840, foreground="#333", text=(
            "Todos os terminais usam o mesmo IP e porta e cada um recebe só a resposta da própria consulta. "
            "TC506: teclado PS/2 na lateral, tecla P, senha admin, parte de rede. G2 E: página do terminal. "
            "No teste, cada terminal que conectar entra na lista (clique duplo para dar nome).")).pack(anchor="w", pady=(4, 6))

        colunas = ("nome", "ip", "loja", "situacao", "consulta")
        self.arvore = ttk.Treeview(self.area, columns=colunas, show="headings", height=6, selectmode="browse")
        for c, titulo, largura in (("nome", "Nome", 120), ("ip", "IP", 110), ("loja", "Filial / região / consumidor", 170),
                                   ("situacao", "Situação", 190), ("consulta", "Última consulta", 300)):
            self.arvore.heading(c, text=titulo)
            self.arvore.column(c, width=largura, stretch=c == "consulta")
        self.arvore.pack(fill="x")
        self.arvore.bind("<Double-1>", lambda _e: self._editar_terminal())

        botoes = ttk.Frame(self.area)
        botoes.pack(fill="x", pady=6)
        ttk.Button(botoes, text="Adicionar...", command=lambda: self._editar_terminal(novo=True)).pack(side="left")
        ttk.Button(botoes, text="Editar...", command=self._editar_terminal).pack(side="left", padx=6)
        ttk.Button(botoes, text="Remover", command=self._remover_terminal).pack(side="left")
        self.bt_teste_term = ttk.Button(botoes, style="Accent.TButton", text="Iniciar teste", command=self.iniciar_teste_terminal)
        self.bt_teste_term.pack(side="right")
        ttk.Button(botoes, text="Parar teste", command=self.parar_teste_terminal).pack(side="right", padx=6)
        self.var_desconhecidos = tk.BooleanVar(value=getattr(self, "aceitar_desconhecidos",
                                                             self.salvo.get("ACEITAR_DESCONHECIDOS", "S") != "N"))
        ttk.Checkbutton(self.area, variable=self.var_desconhecidos, text=(
            "Atender também terminais que não estão na lista (usam a loja do passo 2)")).pack(anchor="w")
        self.caixa_log(6)
        self._atualizar_arvore()

    def _texto_loja(self, t: Terminal) -> str:
        filial_padrao, regiao_padrao, codcli_padrao = self.loja_escolhida
        filial = t.filial or filial_padrao
        regiao = t.regiao if t.regiao is not None else (regiao_padrao if filial == filial_padrao else "da filial")
        codcli = t.codcli if t.codcli is not None else codcli_padrao
        return f"{filial} / {regiao} / {codcli}" + ("" if t.ativo else "  (desativado)")

    def _atualizar_arvore(self):
        if not getattr(self, "arvore", None) or not self.arvore.winfo_exists():
            return
        selecao = self.arvore.selection()
        self.arvore.delete(*self.arvore.get_children())
        for t in self.terminais:
            s = self.situacoes.get(t.ip)
            if s is None:
                situacao, consulta = ("aguardando" if self.servidor_teste else "-"), ""
            else:
                situacao = ("conectado" if s.conectado else "desconectado") + (f" · {s.modelo}" if s.modelo else "")
                consulta = f"{s.ultima_consulta.split()[1]}  {s.ultimo_resultado}" if s.consultas else ""
            self.arvore.insert("", "end", iid=t.ip, values=(t.nome, t.ip, self._texto_loja(t), situacao, consulta))
        if selecao and self.arvore.exists(selecao[0]):
            self.arvore.selection_set(selecao[0])

    def _evento_terminal(self, s: Situacao):
        """Chega do servidor de teste (pela fila): mostra na lista e cadastra terminal novo."""
        self.situacoes[s.ip] = s
        if s.consultas:
            self.terminal_testado = True
        if not any(t.ip == s.ip for t in self.terminais):
            nome = f"Terminal {len(self.terminais) + 1}"
            self.terminais.append(Terminal(nome=nome, ip=s.ip))
            self._sincronizar_teste()
            self.escrever(f"✓ Terminal novo em {s.ip} adicionado como \"{nome}\": clique duas vezes nele para dar o nome.", "ok")
        self._atualizar_arvore()

    def _editar_terminal(self, novo: bool = False):
        if novo:
            t = Terminal(nome=f"Terminal {len(self.terminais) + 1}", ip="")
        else:
            selecao = self.arvore.selection()
            if not selecao:
                messagebox.showinfo("Terminais", "Escolha um terminal na lista.")
                return
            t = next(x for x in self.terminais if x.ip == selecao[0])
        janela = tk.Toplevel(self.raiz)
        janela.title("Terminal")
        janela.transient(self.raiz)
        janela.grab_set()
        campos = {}
        opcoes_filial = ["(a do passo 2)"] + list(self.filiais)
        linhas = (("Nome", "nome", t.nome), ("IP do terminal", "ip", t.ip),
                  ("Região de preço (vazio = a da loja)", "regiao", "" if t.regiao is None else str(t.regiao)),
                  ("Consumidor final (vazio = o do passo 2)", "codcli", "" if t.codcli is None else str(t.codcli)))
        for i, (rotulo, chave, valor) in enumerate(linhas):
            ttk.Label(janela, text=rotulo + ":").grid(row=i, column=0, sticky="e", padx=8, pady=4)
            e = ttk.Entry(janela, width=30)
            e.insert(0, valor)
            e.grid(row=i, column=1, sticky="w", padx=8)
            campos[chave] = e
        ttk.Label(janela, text="Filial:").grid(row=4, column=0, sticky="e", padx=8, pady=4)
        cb = ttk.Combobox(janela, state="readonly", width=45, values=opcoes_filial)
        cb.set(next((r for r, c in self.filiais.items() if c == t.filial), opcoes_filial[0]))
        cb.grid(row=4, column=1, sticky="w", padx=8)
        ativo = tk.BooleanVar(value=t.ativo)
        ttk.Checkbutton(janela, text="Ativo", variable=ativo).grid(row=5, column=1, sticky="w", padx=8, pady=4)

        def salvar():
            import ipaddress

            ip = campos["ip"].get().strip()
            try:
                ipaddress.IPv4Address(ip)
                regiao = int(campos["regiao"].get()) if campos["regiao"].get().strip() else None
                codcli = int(campos["codcli"].get()) if campos["codcli"].get().strip() else None
            except ValueError:
                messagebox.showwarning("Terminal", "IP inválido, ou região/consumidor não são números.", parent=janela)
                return
            if any(x.ip == ip and x is not t for x in self.terminais):
                messagebox.showwarning("Terminal", f"Já existe um terminal com o IP {ip}.", parent=janela)
                return
            t.nome = campos["nome"].get().strip() or ip
            t.ip, t.regiao, t.codcli, t.ativo = ip, regiao, codcli, ativo.get()
            t.filial = self.filiais.get(cb.get(), "")
            if novo:
                self.terminais.append(t)
            self._sincronizar_teste()
            self._atualizar_arvore()
            janela.destroy()

        ttk.Button(janela, text="Salvar", command=salvar).grid(row=6, column=1, sticky="e", padx=8, pady=10)
        ttk.Button(janela, text="Cancelar", command=janela.destroy).grid(row=6, column=0, sticky="w", padx=8, pady=10)

    def _remover_terminal(self):
        selecao = self.arvore.selection()
        if selecao and messagebox.askyesno("Terminais", f"Remover o terminal {selecao[0]} da lista?"):
            self.terminais = [t for t in self.terminais if t.ip != selecao[0]]
            self.situacoes.pop(selecao[0], None)
            self._sincronizar_teste()
            self._atualizar_arvore()

    def _fonte_do_terminal(self, t: Terminal) -> "FontePeloBanco":
        filial_padrao, regiao_padrao, codcli_padrao = self.loja_escolhida
        filial = t.filial or filial_padrao
        regiao = t.regiao if t.regiao is not None else (regiao_padrao if filial == filial_padrao else None)
        if regiao is None:
            regiao = self.banco.regiao(filial)
        return FontePeloBanco(self.banco, filial, regiao, t.codcli if t.codcli is not None else codcli_padrao)

    def _sincronizar_teste(self):
        """Lista mudou durante o teste: o servidor de teste passa a usar a loja nova de cada terminal."""
        if self.servidor_obj is not None:
            self.servidor_obj.por_ip = {t.ip: (t, self._fonte_do_terminal(t)) for t in self.terminais}
            self.servidor_obj.aceitar_desconhecidos = True  # no teste, todo terminal aparece

    def _host_banco(self) -> str:
        import re

        m = re.search(r"\(HOST=([^)]+)\)", self.banco.dsn, re.I) if self.banco else None
        host = m.group(1) if m else (self.banco.dsn.split(":")[0] if self.banco else "8.8.8.8")
        return host if host.replace(".", "").isdigit() else "8.8.8.8"

    def iniciar_teste_terminal(self):
        if self.servidor_teste:
            return
        try:
            porta = int(self.e_porta_term.get())
        except ValueError:
            messagebox.showwarning("Porta", "Porta inválida.")
            return
        rodar_oculto("schtasks", "/End", "/TN", TAREFA)  # o servidor instalado solta a porta durante o teste
        if not porta_livre(porta):
            self.escrever(f"✗ A porta {porta} está em uso por outro programa (ex.: o servidor de demonstração da "
                          "Gertec, ServUni). Feche-o e clique de novo.", "erro")
            return
        self._liberar_firewall(porta)
        from .servidor import Servidor

        filial, regiao, codcli = self.loja_escolhida
        self.servidor_obj = Servidor(FontePeloBanco(self.banco, filial, regiao, codcli),
                                     ao_evento=lambda s: self.eventos.put(copy.deepcopy(s)))
        self._sincronizar_teste()
        logger = logging.getLogger("buscapreco")
        logger.setLevel(logging.INFO)
        self.manipulador = LogParaFila(self.fila)
        logger.addHandler(self.manipulador)
        laco = asyncio.new_event_loop()
        servidor = self.servidor_obj

        def rodar():
            asyncio.set_event_loop(laco)
            srv = laco.run_until_complete(asyncio.start_server(servidor.atender, "0.0.0.0", porta))
            self.fila.put(f"Esperando os terminais em {self.ip}:{porta}... (cada terminal tenta de tempos em tempos)")
            laco.run_forever()
            srv.close()
            laco.run_until_complete(srv.wait_closed())

        threading.Thread(target=rodar, daemon=True).start()
        self.servidor_teste = laco
        self.bt_teste_term.state(["disabled"])
        self._atualizar_arvore()

    def parar_teste_terminal(self):
        if self.servidor_teste:
            self.servidor_teste.call_soon_threadsafe(self.servidor_teste.stop)
            self.servidor_teste = None
            self.servidor_obj = None
            logging.getLogger("buscapreco").removeHandler(self.manipulador)
            self.escrever("Teste parado.")
            if hasattr(self, "bt_teste_term") and self.bt_teste_term.winfo_exists():
                self.bt_teste_term.state(["!disabled"])

    def _liberar_firewall(self, porta: int):
        nome = f"BuscaPreco TCP {porta}"
        if rodar_oculto("netsh", "advfirewall", "firewall", "show", "rule", f"name={nome}").returncode == 0:
            return
        r = rodar_oculto("netsh", "advfirewall", "firewall", "add", "rule", f"name={nome}", "dir=in",
                         "action=allow", "protocol=TCP", f"localport={porta}")
        if r.returncode == 0:
            self.escrever(f"✓ Firewall do Windows liberado para a porta {porta}", "ok")
        else:
            self.escrever(f"Aviso: não consegui liberar a porta {porta} no firewall (abra o assistente como "
                          "administrador ou libere manualmente).", "erro")

    # ---------------------------------------------------------------- passo 4
    def passo_concluir(self):
        self.titulo.configure(text="Concluir")
        self.bt_avancar.state(["disabled"])
        filial, regiao, codcli = self.loja_escolhida
        banco = self.banco.dsn if "(" not in self.banco.dsn else resumo(self.banco.dsn)
        linhas = [
            ("Banco", f"{banco}   ·   esquema {self.banco.dono}"),
            ("Usuário de leitura", f"{self.banco.usuario}   (senha guardada criptografada, não exibida)"),
            ("Loja", f"filial {filial}   ·   região de preço {regiao}   ·   consumidor final {codcli}"),
            ("Porta dos terminais", str(self.porta_escolhida)),
            ("Terminais", ", ".join(f"{t.nome} ({t.ip})" for t in self.terminais) or "nenhum cadastrado"),
            ("Fora da lista", "atendidos com a loja acima" if self.aceitar_desconhecidos else "recusados"),
        ]
        grade = ttk.Frame(self.area)
        grade.pack(fill="x", pady=(0, 6))
        for n, (rotulo, valor) in enumerate(linhas):
            ttk.Label(grade, text=rotulo, style="Sub.TLabel").grid(row=n, column=0, sticky="w", pady=3, padx=(0, 18))
            ttk.Label(grade, text=valor, wraplength=640).grid(row=n, column=1, sticky="w", pady=3)
        ttk.Label(self.area, wraplength=840, text=(
            f"Os dados de acesso ficam criptografados em {cofre.arquivo_config()}, com a chave deste computador: "
            "o arquivo não abre em outro computador nem pode ser lido no Bloco de Notas.")).pack(anchor="w", pady=6)
        ttk.Button(self.area, style="Accent.TButton", text="Gravar e iniciar o servidor", command=self.gravar).pack(anchor="w", pady=8)
        self.caixa_log(6)

    def gravar(self):
        filial, regiao, codcli = self.loja_escolhida
        valores = {
            "FONTE": "winthor", "ORACLE_DSN": self.banco.dsn, "ORACLE_USUARIO": self.banco.usuario,
            "ORACLE_SENHA": self.banco.senha,
            "ORACLE_ESQUEMA": "" if self.banco.dono.upper() == self.banco.usuario.upper() else self.banco.dono,
            "FILIAL": filial, "NUMREGIAO": str(regiao), "CODCLI_CONSUMIDOR": str(codcli), "PORTA": str(self.porta_escolhida),
            "TERMINAIS": cadastro.para_texto(self.terminais),
            "ACEITAR_DESCONHECIDOS": "S" if self.aceitar_desconhecidos else "N",
        }
        try:
            arquivo = cofre.gravar(valores)
        except OSError as erro:
            self.escrever(f"✗ Não consegui gravar: {erro}. Abra o assistente como administrador.", "erro")
            return
        self.escrever(f"✓ Configuração gravada (criptografada) em {arquivo}", "ok")
        self._limpar_env_antigo()
        if rodar_oculto("schtasks", "/Query", "/TN", TAREFA).returncode == 0:
            rodar_oculto("schtasks", "/End", "/TN", TAREFA)
            r = rodar_oculto("schtasks", "/Run", "/TN", TAREFA)
            if r.returncode == 0:
                self.escrever("✓ Servidor iniciado. Ele também inicia sozinho quando o computador ligar.", "ok")
            else:
                self.escrever(f"✗ Não consegui iniciar o servidor: {r.stderr.strip()}", "erro")
        else:
            self.escrever("Servidor não instalado como tarefa do Windows: abra o BuscaPreco.exe para iniciar.")
        self.raiz.protocol("WM_DELETE_WINDOW", self.raiz.destroy)
        self.bt_avancar.configure(text="Fechar", command=self.raiz.destroy)
        self.bt_avancar.state(["!disabled"])
        self.bt_voltar.state(["disabled"])

    def _limpar_env_antigo(self):
        """Senha em texto puro num .env antigo (instalação de teste): apaga a linha da senha."""
        arquivo = config.RAIZ / ".env"
        if not arquivo.is_file():
            return
        linhas = arquivo.read_text(encoding="utf-8").splitlines()
        if any(l.startswith("ORACLE_SENHA=") and l.strip() != "ORACLE_SENHA=" for l in linhas):
            if messagebox.askyesno("Arquivo .env", f"O arquivo {arquivo} tem a senha do banco em texto puro.\n\n"
                                   "Apagar a senha dele? (a configuração criptografada já tem tudo)"):
                arquivo.write_text("\n".join("ORACLE_SENHA=" if l.startswith("ORACLE_SENHA=") else l
                                             for l in linhas) + "\n", encoding="utf-8")
                self.escrever("✓ Senha apagada do .env antigo", "ok")


def main():
    if sys.platform != "win32":
        raise SystemExit("O assistente roda no Windows.")
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    if "--reiniciar" in sys.argv:
        rodar_oculto("schtasks", "/End", "/TN", TAREFA)
        rodar_oculto("schtasks", "/Run", "/TN", TAREFA)
        return
    raiz = tk.Tk()
    Assistente(raiz, "terminais" if "--terminais" in sys.argv else None)
    raiz.mainloop()


if __name__ == "__main__":
    main()
