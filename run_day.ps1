# Run one agent day on a small CPU box: load one SIE model at a time, then plan.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
function Wait-Sie { for ($i = 0; $i -lt 60; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing http://localhost:8080/readyz -TimeoutSec 3).Content -match "ok") { return } } catch {} ; Start-Sleep 3 } }
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent prefetch extract
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent prefetch classify
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent
