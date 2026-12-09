param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000,
    [string]$PostgresBin = 'C:\Program Files\PostgreSQL\17\bin'
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$python = Join-Path $project '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'The project virtual environment is missing. See DEPLOYMENT.md for setup.'
}
if (-not (Test-Path -LiteralPath (Join-Path $project '.env') -PathType Leaf)) {
    throw 'Configure the existing local PostgreSQL connection and JWT secret in .env first. See DEPLOYMENT.md.'
}

$originalPath = $env:Path
$originalEnvironment = $env:APP_ENVIRONMENT
$originalBackground = $env:BACKGROUND_PREDICTIONS
Push-Location -LiteralPath $project
try {
    if (Test-Path -LiteralPath $PostgresBin -PathType Container) {
        $env:Path = "$PostgresBin;$originalPath"
    }
    $env:APP_ENVIRONMENT = 'development'
    $env:BACKGROUND_PREDICTIONS = 'false'
    & $python -m uvicorn backend.main:app --host 127.0.0.1 --port $Port
    if ($LASTEXITCODE -ne 0) {
        throw "Uvicorn exited with code $LASTEXITCODE."
    }
}
finally {
    $env:Path = $originalPath
    $env:APP_ENVIRONMENT = $originalEnvironment
    $env:BACKGROUND_PREDICTIONS = $originalBackground
    Pop-Location
}
