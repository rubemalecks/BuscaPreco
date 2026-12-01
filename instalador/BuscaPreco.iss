; Instalador do BuscaPreco (Inno Setup 6).
; Antes: python -m PyInstaller --noconfirm --distpath dist --workpath build instalador/BuscaPreco.spec
;        python ferramentas/baixar_instantclient.py
; Gerar:  ISCC.exe instalador\BuscaPreco.iss      (ou ferramentas\gerar_instalador.bat)

#define Versao "0.3.7"

[Setup]
AppId={{6F2B3D7A-4C1E-4E8B-9B7F-BUSCAPRECO01}
AppName=BuscaPreco
AppVersion={#Versao}
AppPublisher=BuscaPreco (código aberto)
DefaultDirName={autopf}\BuscaPreco
DefaultGroupName=BuscaPreco
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=BuscaPreco-Setup-{#Versao}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=..\LICENSE
UninstallDisplayName=BuscaPreco
UninstallDisplayIcon={app}\BuscaPreco.exe
SetupIconFile=..\recursos\icone.ico
WizardImageFile=..\recursos\instalador-grande.bmp
WizardSmallImageFile=..\recursos\instalador-pequeno.bmp
CloseApplications=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "..\dist\BuscaPreco\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\instantclient\*"; DestDir: "{app}\instantclient"; Flags: recursesubdirs ignoreversion
Source: "tarefa.ps1"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{commonappdata}\BuscaPreco"

[Icons]
Name: "{group}\BuscaPreco (ícone na bandeja)"; Filename: "{app}\BuscaPrecoBandeja.exe"
Name: "{group}\Configurar BuscaPreco"; Filename: "{app}\BuscaPrecoConfig.exe"
; Ícone da bandeja abre com o login de qualquer usuário.
Name: "{commonstartup}\BuscaPreco"; Filename: "{app}\BuscaPrecoBandeja.exe"
Name: "{group}\Pasta de dados e log (administrador)"; Filename: "{commonappdata}\BuscaPreco"
Name: "{group}\Desinstalar BuscaPreco"; Filename: "{uninstallexe}"

[Run]
; Pasta de dados: administradores e sistema gravam; usuários só leem log e situação (o config.dat tem permissão só de administradores).
Filename: "{sys}\icacls.exe"; Parameters: """{commonappdata}\BuscaPreco"" /inheritance:r /grant:r *S-1-5-32-544:(OI)(CI)F *S-1-5-18:(OI)(CI)F *S-1-5-32-545:(OI)(CI)RX"; Flags: runhidden; StatusMsg: "Protegendo a pasta de configuração..."
; Firewall do Windows: libera o servidor para os terminais da rede.
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""BuscaPreco"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""BuscaPreco"" dir=in action=allow program=""{app}\BuscaPreco.exe"" enable=yes"; Flags: runhidden; StatusMsg: "Liberando o firewall..."
; Tarefa do Windows que roda o servidor ao ligar o computador.
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\tarefa.ps1"" -Exe ""{app}\BuscaPreco.exe"""; Flags: runhidden; StatusMsg: "Criando a tarefa do servidor..."
; Instalação nova: abre o assistente. Atualização (já existe config.dat): mantém tudo e só religa o servidor.
Filename: "{app}\BuscaPrecoConfig.exe"; Description: "Configurar agora (banco do WinThor e terminais)"; Flags: postinstall waituntilterminated runascurrentuser; Check: not JaConfigurado
Filename: "powershell.exe"; Parameters: "-NoProfile -Command Start-ScheduledTask -TaskName BuscaPreco"; Flags: runhidden; Check: JaConfigurado; StatusMsg: "Religando o servidor..."
Filename: "{app}\BuscaPrecoConfig.exe"; Description: "Abrir as configurações (dados atuais mantidos)"; Flags: postinstall waituntilterminated unchecked runascurrentuser; Check: JaConfigurado
Filename: "{app}\BuscaPrecoBandeja.exe"; Description: "Mostrar o ícone do BuscaPreco na bandeja"; Flags: postinstall nowait runasoriginaluser

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM BuscaPrecoBandeja.exe"; Flags: runhidden; RunOnceId: "FecharBandeja"
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\tarefa.ps1"" -Remover"; Flags: runhidden; RunOnceId: "RemoverTarefa"
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM BuscaPreco.exe"; Flags: runhidden; RunOnceId: "FecharServidor"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""BuscaPreco"""; Flags: runhidden; RunOnceId: "RemoverFirewall"

[Code]
// Atualização por cima: mesma AppId, mesma pasta; os dados do cliente ficam em {commonappdata}\BuscaPreco
// (config.dat criptografado, terminais, log, consultas) e o instalador não mexe neles.

function JaConfigurado: Boolean;
begin
  Result := FileExists(ExpandConstant('{commonappdata}\BuscaPreco\config.dat'));
end;

// Antes de copiar: para o servidor e fecha o ícone, para os arquivos não ficarem presos.
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Codigo: Integer;
begin
  Exec('powershell.exe', '-NoProfile -Command "Stop-ScheduledTask -TaskName BuscaPreco -ErrorAction SilentlyContinue"',
       '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM BuscaPreco.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM BuscaPrecoBandeja.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  Result := '';
end;

// Desinstalação: pergunta se apaga também os dados do cliente (desinstalação completa).
// Sem pergunta: "unins000.exe /SILENT /COMPLETO" apaga tudo; só /SILENT mantém os dados.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Pasta: String;
  Apagar: Boolean;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Pasta := ExpandConstant('{commonappdata}\BuscaPreco');
    if not DirExists(Pasta) then
      exit;
    if UninstallSilent then
      Apagar := Pos('/COMPLETO', Uppercase(GetCmdTail)) > 0
    else
      Apagar := MsgBox('Desinstalação completa?' + #13#10#13#10 +
        'SIM: apaga também a configuração (banco, senha criptografada, loja e terminais), o log e o ' +
        'histórico de consultas. Nada do BuscaPreco fica no computador.' + #13#10#13#10 +
        'NÃO: mantém esses dados em ' + Pasta + ', para reinstalar sem configurar de novo.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
    if Apagar then
      DelTree(Pasta, True, True, True);
  end;
end;
