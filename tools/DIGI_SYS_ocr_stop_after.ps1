# Stop OCR workers after N minutes, then merge results into master DB.
param([int]$Minutes = 120)
Start-Sleep -Seconds ($Minutes * 60)
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*DIGI_SYS_ocr_worker.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Set-Location 'D:\DIGI_SYS_학교별_서술형DB'
$env:PYTHONIOENCODING = 'utf-8'
python DIGI_SYS_ocr_merge.py 2>&1 | Out-File -Encoding utf8 '_ocr\_final_merge.log'
