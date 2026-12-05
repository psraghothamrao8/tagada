# Full day + demo reply + benchmark, one SIE model in memory at a time.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
$reply = "Bhai 1,27,000 ka RTGS 10 tarikh ko pakka kar denge, thoda sa delay ho gaya."
function Wait-Sie { for ($i = 0; $i -lt 60; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing http://localhost:8080/readyz -TimeoutSec 3).Content -match "ok") { return } } catch {} ; Start-Sleep 3 } }
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent prefetch extract
python -c "from tagada import sie, ledger; sie.extract('$reply', ledger.CHAT_LABELS, threshold=0.3)"
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent prefetch classify
python -c "from tagada import ledger; ledger.classify_intent('$reply')"
docker restart sie | Out-Null; Wait-Sie
python -m tagada.agent
python -c "from tagada import agent; import json; o=agent.run({'sharma':[{'date':'2026-12-07','time':'11:05','from':'buyer','text':'$reply'}]}); b=[x for x in o['buyers'] if x['id']=='sharma'][0]; print('REPLY', [a.get('action') for a in b['plan']['actions']], [(p['date'],p['state']) for p in b['facts']['promises']])"
python -m tagada.bench
"FINAL DONE"
