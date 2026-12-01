"""Visual das janelas: tema do Windows 11 (Sun Valley), cores da marca, logo e ícone."""

import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

AZUL = "#0A7CCB"
TEXTO = "#1B2430"
CINZA = "#5B6573"
FUNDO_SUAVE = "#F4F7FA"
VERDE = "#0A7A2F"
VERMELHO = "#B00020"
FONTE = "Segoe UI Variable Text" if sys.getwindowsversion().build >= 22000 else "Segoe UI"


def recurso(nome: str) -> Path:
    """Arquivo de recursos/ no projeto ou dentro do executável."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / "recursos" / nome


def aplicar_tema(raiz: tk.Tk, titulo: str) -> None:
    raiz.title(titulo)
    try:
        import sv_ttk

        sv_ttk.set_theme("light")
    except Exception:
        pass
    try:
        raiz.iconbitmap(default=str(recurso("icone.ico")))
    except tk.TclError:
        pass
    _id_proprio_na_barra_de_tarefas()
    estilo = ttk.Style()
    estilo.configure(".", font=(FONTE, 10))
    estilo.configure("Titulo.TLabel", font=(FONTE, 15, "bold"), foreground=TEXTO)
    estilo.configure("Grande.TLabel", font=(FONTE, 12, "bold"), foreground=TEXTO)
    estilo.configure("Sub.TLabel", foreground=CINZA)
    estilo.configure("Marca.TLabel", font=(FONTE, 13, "bold"), foreground=TEXTO)
    estilo.configure("Passo.TLabel", font=(FONTE, 9), foreground="#8A94A3")
    estilo.configure("PassoAtual.TLabel", font=(FONTE, 9, "bold"), foreground=AZUL)
    estilo.configure("PassoFeito.TLabel", font=(FONTE, 9), foreground=VERDE)
    estilo.configure("Treeview", rowheight=28)
    estilo.configure("Credito.TLabel", font=(FONTE, 8), foreground="#A0A8B4")


def _id_proprio_na_barra_de_tarefas():
    """Sem isso, rodando por python.exe, a barra de tarefas mostra o ícone do Python."""
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("BuscaPreco.Configuracao")
    except Exception:
        pass


class Cabecalho:
    """Faixa do topo: logo + nome à esquerda, passos à direita (atual em azul, feitos com ✓)."""

    def __init__(self, raiz: tk.Tk, passos: list[str], subtitulo: str = "Configuração"):
        faixa = ttk.Frame(raiz, padding=(18, 12, 18, 8))
        faixa.pack(fill="x")
        try:
            from PIL import Image, ImageTk

            self._logo = ImageTk.PhotoImage(Image.open(recurso("logo.png")).resize((40, 40), Image.LANCZOS))
            ttk.Label(faixa, image=self._logo).pack(side="left")
        except Exception:
            self._logo = None
        nome = ttk.Frame(faixa)
        nome.pack(side="left", padx=10)
        ttk.Label(nome, text="BuscaPreco", style="Marca.TLabel").pack(anchor="w")
        ttk.Label(nome, text=subtitulo, style="Sub.TLabel").pack(anchor="w")
        self.rotulos = []
        caixa = ttk.Frame(faixa)
        caixa.pack(side="right")
        for i, texto in enumerate(passos):
            if i:
                ttk.Label(caixa, text="›", style="Passo.TLabel").pack(side="left", padx=6)
            rotulo = ttk.Label(caixa, text=f"{i + 1}  {texto}", style="Passo.TLabel")
            rotulo.pack(side="left")
            self.rotulos.append((rotulo, texto))
        ttk.Separator(raiz).pack(fill="x")

    def marcar(self, atual: int) -> None:
        for i, (rotulo, texto) in enumerate(self.rotulos):
            if i < atual:
                rotulo.configure(text=f"✓  {texto}", style="PassoFeito.TLabel")
            elif i == atual:
                rotulo.configure(text=f"{i + 1}  {texto}", style="PassoAtual.TLabel")
            else:
                rotulo.configure(text=f"{i + 1}  {texto}", style="Passo.TLabel")


GITHUB = "https://github.com/rubemalecks"


def credito(pai) -> tk.Label:
    """Crédito discreto (cinza claro, pequeno) com o link do autor; clicar abre no navegador."""
    import webbrowser

    fundo = ttk.Style().lookup("TFrame", "background") or "#FAFAFA"
    rotulo = tk.Label(pai, text="Código aberto · github.com/rubemalecks", font=(FONTE, 8), fg="#A0A8B4",
                      bg=fundo, cursor="hand2", borderwidth=0)
    rotulo.bind("<Button-1>", lambda _e: webbrowser.open(GITHUB))
    # o tema Sun Valley repinta rótulos clássicos depois de criados: reaplica a cor quando aparece na tela
    rotulo.bind("<Map>", lambda _e: rotulo.configure(fg="#A0A8B4"), add="+")
    return rotulo


def caixa_texto(pai, altura: int) -> tk.Text:
    """Área de mensagens: fundo suave, sem borda, cores de sucesso e erro."""
    texto = tk.Text(pai, height=altura, wrap="word", font=("Cascadia Mono", 9), state="disabled",
                    background=FUNDO_SUAVE, foreground=TEXTO, relief="flat", borderwidth=0,
                    highlightthickness=1, highlightbackground="#E3E8EE", padx=10, pady=8)
    texto.tag_configure("ok", foreground=VERDE)
    texto.tag_configure("erro", foreground=VERMELHO)
    return texto
