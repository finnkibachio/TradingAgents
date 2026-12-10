# Start the gs-quant MCP server on this machine only (http://127.0.0.1:4301/mcp). Leave it running.
# With CLIENT_ID and CLIENT_SECRET set (or in a .env file here), Marquee's tools are served too.
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
Set-Location $PSScriptRoot
& $python -m gsq_bridge @args
