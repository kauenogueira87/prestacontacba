# Instala o robô do PrestaConta CBA neste computador (rode uma vez).
# Como rodar: botão direito no arquivo > "Executar com o PowerShell".
# O que ele faz:
#   1. instala Git e Python, se faltarem (via winget, a loja de programas do Windows);
#   2. baixa o código em Downloads\prestacontacba;
#   3. instala as duas bibliotecas que o robô usa;
#   4. agenda o robô para todo dia às 03:23 (acorda o computador se estiver em suspensão);
#   5. roda o robô uma vez agora. No primeiro envio o GitHub pede login no navegador.

$ErrorActionPreference = 'Continue'
function Tem([string]$c) { return [bool](Get-Command $c -ErrorAction SilentlyContinue) }
function AtualizaPath { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }
function Pare([string]$msg) { Write-Host ''; Write-Host ('PAROU: ' + $msg) -ForegroundColor Red; Read-Host 'Aperte Enter para fechar'; exit 1 }

Write-Host '1/5 Verificando Git e Python...'
if (-not (Tem git)) {
    winget install --id Git.Git -e --source winget --accept-source-agreements --accept-package-agreements
    AtualizaPath
    if (-not (Tem git)) { $env:Path += ';C:\Program Files\Git\cmd' }
}
if (-not (Tem git)) { Pare 'não consegui instalar o Git. Instale em https://git-scm.com e rode de novo.' }
$py = ''
if (Tem py) { $py = 'py' } elseif ((Tem python) -and ((& python --version 2>&1) -match 'Python 3')) { $py = 'python' }
if (-not $py) {
    winget install --id Python.Python.3.12 -e --source winget --accept-source-agreements --accept-package-agreements
    AtualizaPath
    if (Tem py) { $py = 'py' } elseif (Tem python) { $py = 'python' }
}
if (-not $py) { Pare 'não consegui instalar o Python. Instale em https://www.python.org (marque "Add to PATH") e rode de novo.' }
Write-Host ('   Git: ' + (git --version) + ' | Python: ' + (& $py --version 2>&1))

Write-Host '2/5 Baixando o código...'
$dir = Join-Path $env:USERPROFILE 'Downloads\prestacontacba'
if (Test-Path (Join-Path $dir '.git')) { git -C $dir pull --ff-only origin main } else { git clone https://github.com/kauenogueira87/prestacontacba.git $dir }
if (-not (Test-Path (Join-Path $dir 'robo\rodar_no_pc.ps1'))) { Pare 'o código não foi baixado.' }

Write-Host '3/5 Instalando bibliotecas...'
& $py -m pip install --user --upgrade requests beautifulsoup4
if ($LASTEXITCODE -ne 0) { Pare 'não consegui instalar as bibliotecas do Python.' }

Write-Host '4/5 Agendando para todo dia às 03:23...'
$acao = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -ExecutionPolicy Bypass -File "' + $dir + '\robo\rodar_no_pc.ps1"') -WorkingDirectory $dir
$quando = New-ScheduledTaskTrigger -Daily -At '03:23'
$cfg = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 5)
Register-ScheduledTask -TaskName 'PrestaContaCBA' -Action $acao -Trigger $quando -Settings $cfg -Description 'Coleta diária dos dados da Câmara de Cuiabá e envio ao GitHub (prestacontacba).' -Force | Out-Null
if (-not (Get-ScheduledTask -TaskName 'PrestaContaCBA' -ErrorAction SilentlyContinue)) { Pare 'não consegui criar a tarefa agendada.' }
Write-Host '   Tarefa "PrestaContaCBA" criada no Agendador de Tarefas.'

Write-Host '5/5 Rodando o robô uma vez agora (pode levar de 20 minutos a 3 horas)...'
Write-Host '   Na hora de enviar, o GitHub pode abrir o navegador pedindo login: entre com a sua conta.'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'robo\rodar_no_pc.ps1')
if ($LASTEXITCODE -eq 0) { Write-Host ''; Write-Host 'Pronto. Coleta enviada; o GitHub está validando e publicando.' -ForegroundColor Green }
else { Write-Host ''; Write-Host ('A primeira execução falhou. Veja o log em ' + $dir + '\logs') -ForegroundColor Yellow }
Read-Host 'Aperte Enter para fechar'
