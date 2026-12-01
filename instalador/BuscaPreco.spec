# Gera dist/BuscaPreco/ com três programas que dividem as mesmas bibliotecas:
#   BuscaPreco.exe        servidor (sem janela; roda como tarefa do Windows)
#   BuscaPrecoConfig.exe  assistente de configuração (pede administrador)
#   BuscaPrecoBandeja.exe ícone na bandeja (consultas ao vivo, terminais, log, atalhos)
# Uso (na pasta do projeto): python -m PyInstaller --noconfirm instalador/BuscaPreco.spec
# O Instant Client (instantclient/) é copiado ao lado dos .exe pelo instalador.
import os
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))
ICONE = os.path.join(RAIZ, "recursos", "icone.ico")
ocultos = collect_submodules("oracledb") + collect_submodules("buscapreco") + ["pystray._win32"]
dados = [(os.path.join(RAIZ, "recursos", n), "recursos") for n in
         ("icone.ico", "logo.png", "logo-64.png", "bandeja-ok.png", "bandeja-erro.png")]
dados += collect_data_files("sv_ttk")


def analise(script):
    return Analysis([os.path.join(SPECPATH, script)], pathex=[RAIZ], hiddenimports=ocultos, datas=dados,
                    excludes=["numpy", "pandas", "matplotlib"])


a_srv = analise("servidor_main.py")
a_cfg = analise("assistente_main.py")
a_bnd = analise("bandeja_main.py")

exe_srv = EXE(PYZ(a_srv.pure), a_srv.scripts, [], exclude_binaries=True, name="BuscaPreco",
              console=False, icon=ICONE)
exe_cfg = EXE(PYZ(a_cfg.pure), a_cfg.scripts, [], exclude_binaries=True, name="BuscaPrecoConfig",
              console=False, uac_admin=True, icon=ICONE)
exe_bnd = EXE(PYZ(a_bnd.pure), a_bnd.scripts, [], exclude_binaries=True, name="BuscaPrecoBandeja",
              console=False, icon=ICONE)

COLLECT(exe_srv, a_srv.binaries, a_srv.datas, exe_cfg, a_cfg.binaries, a_cfg.datas,
        exe_bnd, a_bnd.binaries, a_bnd.datas, name="BuscaPreco")
