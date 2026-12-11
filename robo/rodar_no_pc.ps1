# Robô do PrestaConta CBA - parte que roda no computador.
# Coleta na Câmara (que aceita o computador, mas não os servidores do GitHub) e envia o
# arquivo para a branch "coleta". No GitHub, o workflow valida, gera e publica o site.
# Agendado pelo instalar_robo.ps1: roda quando o usuário entra no Windows ou desbloqueia a tela,
# no máximo uma vez por dia com sucesso (se falhar, tenta de novo na próxima entrada).

param([switch]$Interativo)
# -Interativo: usado pelo instalador; permite o GitHub abrir a janela de login.
# Sem ele (tarefa agendada), o envio nunca fica esperando login: falha na hora e avisa no registro.

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
if (-not $Interativo) { $env:GCM_INTERACTIVE = 'never'; $env:GIT_TERMINAL_PROMPT = '0' }
Set-Location $repo
$marca = Join-Path $repo 'logs\ultimo_envio.txt'
$hoje = Get-Date -Format 'yyyy-MM-dd'
if ((-not $Interativo) -and (Test-Path $marca) -and ((Get-Content $marca -ErrorAction SilentlyContinue | Select-Object -First 1) -eq $hoje)) {
    exit 0   # já enviou hoje
}
$env:PYTHONIOENCODING = 'utf-8'
New-Item -ItemType Directory -Force -Path (Join-Path $repo 'logs') | Out-Null
$log = Join-Path $repo ('logs\robo-' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '.log')
Start-Transcript -Path $log -Append | Out-Null

function Passo([string]$nome, [scriptblock]$cmd) {
    Write-Host ''
    Write-Host ('== ' + (Get-Date -Format 'HH:mm:ss') + ' ' + $nome)
    & $cmd
    if ($LASTEXITCODE -ne 0) { throw ($nome + ' falhou (código ' + $LASTEXITCODE + ')') }
}

$ok = $false
try {
    $py = 'py'
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { $py = 'python' }

    Passo 'Atualizar o código do robô' { git pull --ff-only origin main }

    Write-Host ''
    Write-Host '== Baixar a última coleta publicada'
    Remove-Item -Recurse -Force estado_bom, estado_novo, estado.tar.gz, coleta.tar.gz -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path estado_bom | Out-Null
    try {
        Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/kauenogueira87/prestacontacba/releases/download/estado/estado.tar.gz' -OutFile estado.tar.gz
        tar -xzf estado.tar.gz -C estado_bom
        Write-Host 'Coleta anterior encontrada: a coleta de hoje será incremental.'
    } catch {
        Write-Host 'Sem coleta anterior publicada: a coleta será completa (2 a 3 horas).'
    }

    $logPy = $log -replace '\.log$', '-coleta.log'
    Write-Host ('   detalhes da coleta em ' + $logPy)
    Passo 'Coletar na Câmara' { & $py -u robo\coletar.py --anterior estado_bom --saida estado_novo 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $logPy | Out-Null }

    Passo 'Empacotar' { tar -czf coleta.tar.gz -C estado_novo . }

    # A branch "coleta" guarda só o último envio (um commit, substituído a cada vez).
    $tmp = Join-Path $env:TEMP ('prestaconta-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    Copy-Item coleta.tar.gz $tmp
    Push-Location $tmp
    try {
        Passo 'Preparar envio' { git init -q -b coleta }
        Passo 'Registrar envio' { git add coleta.tar.gz; git -c user.name='Robo PrestaConta' -c user.email='robo@prestacontacba.local' commit -q -m ('Coleta de ' + (Get-Date -Format 'dd/MM/yyyy HH:mm')) }
        Passo 'Enviar ao GitHub' { git push -f https://github.com/kauenogueira87/prestacontacba.git coleta }
        if ($LASTEXITCODE -ne 0) { Write-Host 'Se o erro fala de login ou autenticação: rode o instalar_robo.ps1 de novo e faça o login do GitHub quando ele pedir.' }
    } finally {
        Pop-Location
        Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
    }
    Set-Content -Path $marca -Value $hoje -Encoding ASCII
    # avisa o GitHub que chegou coleta nova (ele valida e publica na hora)
    Write-Host ''
    Write-Host '== Avisar o GitHub'
    git tag -f coleta-pronta HEAD | Out-Null
    git push -f https://github.com/kauenogueira87/prestacontacba.git refs/tags/coleta-pronta
    if ($LASTEXITCODE -ne 0) { Write-Host 'Não consegui avisar; o GitHub vai pegar a coleta na próxima checagem (a cada 4 horas).' }
    $ok = $true
    Write-Host ''
    Write-Host 'Coleta enviada. O GitHub agora valida e, se estiver tudo certo, publica o site.'
} catch {
    Write-Host ''
    Write-Host ('ERRO: ' + $_)
    Write-Host 'Nada foi enviado. O site continua na última versão boa.'
} finally {
    # guarda só os últimos 30 logs
    Get-ChildItem (Join-Path $repo 'logs') -Filter 'robo-*.log' | Sort-Object Name -Descending | Select-Object -Skip 30 | Remove-Item -ErrorAction SilentlyContinue
    Stop-Transcript | Out-Null
}
if ($ok) { exit 0 } else { exit 1 }
