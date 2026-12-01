# Cria (ou recria) a tarefa do Windows que roda o servidor do BuscaPreco:
# inicia com o computador (sem ninguém logado), como SISTEMA, sem limite de tempo e reiniciando se cair.
# Uso (o instalador chama):  powershell -ExecutionPolicy Bypass -File tarefa.ps1 -Exe "C:\Program Files\BuscaPreco\BuscaPreco.exe"
# Remover:                    powershell -ExecutionPolicy Bypass -File tarefa.ps1 -Remover
param([string]$Exe, [switch]$Remover)

$nome = "BuscaPreco"
$existente = Get-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue
if ($existente) {
    Stop-ScheduledTask -TaskName $nome -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName $nome -Confirm:$false
}
if ($Remover) { exit 0 }

$acao = New-ScheduledTaskAction -Execute $Exe -WorkingDirectory (Split-Path $Exe)
$gatilho = New-ScheduledTaskTrigger -AtStartup
$gatilho.Delay = "PT30S"   # dá tempo para a rede subir
$quem = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$opcoes = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $nome -Action $acao -Trigger $gatilho -Principal $quem -Settings $opcoes `
    -Description "Servidor dos terminais de consulta de preço (BuscaPreco)" | Out-Null
Write-Output "Tarefa $nome criada."
