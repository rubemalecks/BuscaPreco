@echo off
rem Gera dist\BuscaPreco-Setup-x.y.z.exe: executaveis (PyInstaller) + Instant Client + instalador (Inno Setup 6).
cd /d "%~dp0.."
python -m pip install -q -r requirements.txt pyinstaller || exit /b 1
python ferramentas\baixar_instantclient.py || exit /b 1
python -m PyInstaller --noconfirm --log-level WARN --distpath dist --workpath build instalador\BuscaPreco.spec || exit /b 1
set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
"%ISCC%" /Q instalador\BuscaPreco.iss || exit /b 1
echo Instalador gerado na pasta dist.
