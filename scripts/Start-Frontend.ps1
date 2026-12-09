param(
    [ValidateRange(1, 65535)]
    [int]$Port = 5173
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$frontend = Join-Path $project 'frontend'
if (-not (Test-Path -LiteralPath (Join-Path $frontend 'node_modules\vite'))) {
    throw 'Run npm.cmd ci in the frontend folder before starting Vite.'
}
$npm = Get-Command npm.cmd -CommandType Application -ErrorAction Stop
Push-Location -LiteralPath $frontend
try {
    & $npm.Source run dev -- --host 127.0.0.1 --port $Port --strictPort
    if ($LASTEXITCODE -ne 0) {
        throw "Vite exited with code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
