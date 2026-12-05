Set-Location (Split-Path $PSScriptRoot)
$env:PYTHONIOENCODING = "utf-8"
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'uvicorn app:app' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Process -WindowStyle Hidden -FilePath python -ArgumentList '-m','uvicorn','app:app','--port','8000' -RedirectStandardOutput uvicorn.log -RedirectStandardError uvicorn.err
Start-Sleep 8
python docs/shots.py
python docs/render.py
python -c "from PIL import Image; ims=[Image.open('docs/img/'+n).convert('RGB') for n in ['queue.png','buyer_patil.png','buyer_mehta.png','how.png']]; ims=[i.resize((i.width//2,i.height//2)) for i in ims]; ims[0].save('docs/Tagada_product_photos.pdf', save_all=True, append_images=ims[1:], resolution=100)"
python docs/video/record.py
Get-ChildItem docs\*.pdf, docs\video\*.mp4 | Select-Object Name, Length
"MAKE DONE"
