# Instala o robô do PrestaConta CBA neste computador (rode uma vez).
# Como rodar: botão direito no arquivo > "Executar com o PowerShell".
# O que ele faz:
#   1. instala Git e Python, se faltarem (via winget, a loja de programas do Windows);
#   2. baixa o código em Downloads\prestacontacba;
#   3. instala as duas bibliotecas que o robô usa;
#   4. agenda o robô para rodar quando você entra no Windows ou desbloqueia a tela (uma vez por dia);
#   5. pede o login do GitHub (uma vez) e confere se dá para enviar;
#   6. roda o robô uma vez agora.

$ErrorActionPreference = 'Continue'
function Tem([string]$c) { return [bool](Get-Command $c -ErrorAction SilentlyContinue) }
function AtualizaPath { $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User') }
function Pare([string]$msg) { Write-Host ''; Write-Host ('PAROU: ' + $msg) -ForegroundColor Red; Read-Host 'Aperte Enter para fechar'; exit 1 }

Write-Host '1/6 Verificando Git e Python...'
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

Write-Host '2/6 Baixando o código...'
$dir = Join-Path $env:USERPROFILE 'Downloads\prestacontacba'
if (Test-Path (Join-Path $dir '.git')) { git -C $dir pull --ff-only origin main } else { git clone https://github.com/kauenogueira87/prestacontacba.git $dir }
if (-not (Test-Path (Join-Path $dir 'robo\rodar_no_pc.ps1'))) { Pare 'o código não foi baixado.' }

Write-Host '3/6 Instalando bibliotecas...'
& $py -m pip install --user --upgrade requests beautifulsoup4
if ($LASTEXITCODE -ne 0) { Pare 'não consegui instalar as bibliotecas do Python.' }

Write-Host '4/6 Agendando: roda ao entrar no Windows ou desbloquear a tela, uma vez por dia...'
$acao = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "' + $dir + '\robo\rodar_no_pc.ps1"') -WorkingDirectory $dir
$usuario = $env:USERDOMAIN + '\' + $env:USERNAME
$aoEntrar = New-ScheduledTaskTrigger -AtLogOn -User $usuario
$aoEntrar.Delay = 'PT3M'
$cls = Get-CimClass -Namespace 'Root/Microsoft/Windows/TaskScheduler' -ClassName 'MSFT_TaskSessionStateChangeTrigger'
$aoDesbloquear = New-CimInstance -CimClass $cls -ClientOnly
$aoDesbloquear.StateChange = 8
$aoDesbloquear.UserId = $usuario
$aoDesbloquear.Delay = 'PT3M'
$cfg = New-ScheduledTaskSettingsSet -StartWhenAvailable -RunOnlyIfNetworkAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 5)
Register-ScheduledTask -TaskName 'PrestaContaCBA' -Action $acao -Trigger @($aoEntrar, $aoDesbloquear) -Settings $cfg -Description 'Coleta diária dos dados da Câmara de Cuiabá e envio ao GitHub (prestacontacba). Roda uma vez por dia, ao entrar no Windows.' -Force | Out-Null
if (-not (Get-ScheduledTask -TaskName 'PrestaContaCBA' -ErrorAction SilentlyContinue)) { Pare 'não consegui criar a tarefa agendada.' }
Write-Host '   Tarefa "PrestaContaCBA" criada: roda 3 minutos depois que você entra no Windows (uma vez por dia).'

Write-Host '5/6 Login no GitHub (só na primeira vez)...'
Write-Host '   Se abrir uma janela ou o navegador pedindo login do GitHub, entre com a sua conta e autorize.'
git -C $dir push --dry-run https://github.com/kauenogueira87/prestacontacba.git HEAD:refs/heads/teste-de-login
if ($LASTEXITCODE -ne 0) { Pare 'o login no GitHub não foi concluído. Rode o instalador de novo e complete o login quando a janela abrir.' }
Write-Host '   Login OK: o robô consegue enviar.' -ForegroundColor Green

Write-Host '6/6 Rodando o robô uma vez agora (de 30 minutos a 2 horas, o servidor da Câmara é lento)...'
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $dir 'robo\rodar_no_pc.ps1') -Interativo
if ($LASTEXITCODE -eq 0) { Write-Host ''; Write-Host 'Pronto. Coleta enviada; o GitHub está validando e publicando.' -ForegroundColor Green }
else { Write-Host ''; Write-Host ('A primeira execução falhou. Veja o log em ' + $dir + '\logs') -ForegroundColor Yellow }
Read-Host 'Aperte Enter para fechar'
