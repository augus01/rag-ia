# Levanta el Asistente de Reglamentos USS con un solo comando:
#   powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
# Es idempotente: crea lo que falta y reutiliza lo que ya existe. Ctrl+C detiene la web.
param(
    [int]$Puerto = 8000,
    [switch]$SinNavegador
)

# 'Continue' porque docker y uv escriben avisos en stderr; cada paso revisa su codigo de salida.
$ErrorActionPreference = 'Continue'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$Contenedor = 'pgvector-uss'
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

function Write-Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Cyan }
function Stop-Arranque($texto) { Write-Host "`nERROR: $texto" -ForegroundColor Red; exit 1 }

function Find-Programa($nombre, $alternativas) {
    $c = Get-Command $nombre -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($ruta in $alternativas) {
        $r = Get-Item -Path $ruta -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($r) { return $r.FullName }
    }
    return $null
}

function Wait-Hasta($condicion, [int]$segundos, $mensaje) {
    $limite = (Get-Date).AddSeconds($segundos)
    while (-not (& $condicion)) {
        if ((Get-Date) -gt $limite) { Stop-Arranque $mensaje }
        Start-Sleep -Seconds 2
    }
}

$uv = Find-Programa 'uv' @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages\astral-sh.uv_*\uv.exe",
                           "$env:USERPROFILE\.local\bin\uv.exe")
$docker = Find-Programa 'docker' @("$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe")
$ollama = Find-Programa 'ollama' @("$env:LOCALAPPDATA\Programs\Ollama\ollama.exe")
if (-not $uv) { Stop-Arranque 'Falta uv. Instalalo con: winget install --id astral-sh.uv -e' }
if (-not $docker) { Stop-Arranque 'Falta Docker. Instalalo con: winget install --id Docker.DockerDesktop -e' }
if (-not $ollama) { Stop-Arranque 'Falta Ollama. Instalalo con: winget install --id Ollama.Ollama -e' }

$escucha = Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue
if ($escucha) { Stop-Arranque "El puerto $Puerto ya esta en uso. Cierra el otro proceso o usa: .\iniciar.ps1 -Puerto 8001" }

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host 'Se creo .env a partir de .env.example'
}
$conf = @{}
foreach ($linea in Get-Content .env -Encoding UTF8) {
    if ($linea -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$') { $conf[$Matches[1]] = $Matches[2] }
}
$modelos = @($conf['LLM_MODEL'], $conf['EMBED_MODEL']) | Where-Object { $_ }

Write-Paso 'Docker'
& $docker info --format '{{.ServerVersion}}' *> $null
if ($LASTEXITCODE -ne 0) {
    $escritorio = "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    if (-not (Test-Path $escritorio)) { Stop-Arranque 'Docker no responde. Abre Docker Desktop y reintenta.' }
    Write-Host 'Abriendo Docker Desktop (puede tardar un par de minutos)...'
    Start-Process $escritorio
    Wait-Hasta { & $docker info *> $null; $LASTEXITCODE -eq 0 } 240 'Docker Desktop no arranco.'
}

Write-Paso 'PostgreSQL + pgvector'
$existe = & $docker ps -a --filter "name=^$Contenedor$" --format '{{.Names}}'
if ($existe) {
    & $docker start $Contenedor | Out-Null
} else {
    & $docker run -d --name $Contenedor -e POSTGRES_USER=uss -e POSTGRES_PASSWORD=uss_rag `
        -e POSTGRES_DB=rag_uss -p 127.0.0.1:15432:5432 -v pgvector_uss:/var/lib/postgresql/data `
        pgvector/pgvector:pg17 | Out-Null
}
if ($LASTEXITCODE -ne 0) { Stop-Arranque "No se pudo iniciar el contenedor $Contenedor (revisa el mensaje de Docker)." }
# -h 127.0.0.1: durante la inicializacion el servidor temporal solo escucha por socket
Wait-Hasta { & $docker exec $Contenedor pg_isready -h 127.0.0.1 -U uss -d rag_uss *> $null; $LASTEXITCODE -eq 0 } 90 `
    'PostgreSQL no quedo listo. Revisa: docker logs pgvector-uss'

Write-Paso 'Ollama y modelos'
$apiOllama = if ($conf['OLLAMA_HOST']) { $conf['OLLAMA_HOST'] } else { 'http://localhost:11434' }
function Test-Ollama {
    try { Invoke-RestMethod "$apiOllama/api/version" -TimeoutSec 3 | Out-Null; $true } catch { $false }
}
if (-not (Test-Ollama)) {
    Write-Host 'Iniciando ollama serve...'
    Start-Process -FilePath $ollama -ArgumentList 'serve' -WindowStyle Hidden
    Wait-Hasta { Test-Ollama } 60 'Ollama no responde.'
}
$instalados = @((Invoke-RestMethod "$apiOllama/api/tags").models | ForEach-Object { $_.name })
foreach ($m in $modelos) {
    if ($instalados -notcontains $m -and $instalados -notcontains "${m}:latest") {
        Write-Host "Descargando $m..."
        & $ollama pull $m
        if ($LASTEXITCODE -ne 0) { Stop-Arranque "No se pudo descargar $m" }
    }
}

Write-Paso 'Entorno Python 3.12'
if (-not (Test-Path $Python)) {
    & $uv venv --python 3.12 .venv
    if ($LASTEXITCODE -ne 0) { Stop-Arranque 'No se pudo crear .venv' }
}
$marca = '.venv\requirements.sha256'
$hash = (Get-FileHash requirements.txt -Algorithm SHA256).Hash
if (-not (Test-Path $marca) -or (Get-Content $marca -TotalCount 1) -ne $hash) {
    & $uv pip install --python $Python -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Stop-Arranque 'Fallo la instalacion de dependencias.' }
    Set-Content -Path $marca -Value $hash -Encoding Ascii
}

Write-Paso 'Ingesta en pgvector (incremental: omite lo que no cambio)'
& $Python scripts\ingest.py --solo-pg
if ($LASTEXITCODE -ne 0) { Stop-Arranque 'Fallo la ingesta.' }

$url = "http://127.0.0.1:$Puerto"
Write-Paso "Web en $url  (modelo $($conf['LLM_MODEL'])). La primera carga del modelo tarda; Ctrl+C para detener."
if (-not $SinNavegador) {
    # abre el navegador cuando el servidor ya responde
    $abrir = "for(`$i=0;`$i -lt 300;`$i++){try{Invoke-WebRequest -UseBasicParsing '$url' -TimeoutSec 2|Out-Null;" +
             "Start-Process '$url';break}catch{Start-Sleep 1}}"
    Start-Process powershell -ArgumentList '-NoProfile', '-Command', $abrir -WindowStyle Hidden
}
& $Python -m uvicorn uss_rag.web:app --app-dir src --host 127.0.0.1 --port $Puerto
