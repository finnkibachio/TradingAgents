# Run the TradingAgents built here, connected to the gs-quant server:  bridge\tradingagents.ps1 [-p "question"]
if (-not $env:GS_QUANT_MCP_URL) { $env:GS_QUANT_MCP_URL = "http://127.0.0.1:4301/mcp" }
node (Join-Path (Split-Path $PSScriptRoot -Parent) "dist\cli\main.js") @args
