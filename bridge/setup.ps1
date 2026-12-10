# One-time setup: a Python environment with gs-quant and the bridge, and a built TradingAgents.
#   powershell -ExecutionPolicy Bypass -File bridge\setup.ps1
# gs-quant comes from PyPI; to use a clone of github.com/goldmansachs/gs-quant instead, set
# $env:GS_QUANT_SRC to its folder first (keep that path short: Windows refuses its long file names otherwise).
$ErrorActionPreference = "Stop"
$bridge = $PSScriptRoot
$root = Split-Path $bridge -Parent
$python = Join-Path $bridge ".venv\Scripts\python.exe"

if (-not (Test-Path $python)) { py -3 -m venv (Join-Path $bridge ".venv") }
& $python -m pip install --quiet --upgrade pip
if ($env:GS_QUANT_SRC) { & $python -m pip install --quiet -e "$($env:GS_QUANT_SRC)[mcp]" }
else { & $python -m pip install --quiet "gs-quant[mcp]" }
if ($LASTEXITCODE -ne 0) { throw "gs-quant did not install" }
& $python -m pip install --quiet --no-deps -e $bridge
if ($LASTEXITCODE -ne 0) { throw "the bridge did not install" }

Push-Location $root
try {
    if (-not (Test-Path node_modules)) { npm ci --ignore-scripts; if ($LASTEXITCODE -ne 0) { throw "npm ci failed" } }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "the TradingAgents build failed" }
} finally { Pop-Location }
Write-Host "Ready. Start the server with bridge\start-server.ps1, then TradingAgents with bridge\tradingagents.ps1."
