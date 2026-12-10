# Robô do PrestaConta CBA - parte que roda no computador.
# Coleta na Câmara (que aceita o computador, mas não os servidores do GitHub) e envia o
# arquivo para a branch "coleta". No GitHub, o workflow valida, gera e publica o site.
# Agendado pelo instalar_robo.ps1 para todo dia às 03:23.

$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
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

    Passo 'Coletar na Câmara' { & $py robo\coletar.py --anterior estado_bom --saida estado_novo }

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
    } finally {
        Pop-Location
        Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
    }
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
