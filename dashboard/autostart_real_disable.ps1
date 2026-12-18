$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Moonlight-AI-Office.lnk'
if (Test-Path $lnk) { Remove-Item $lnk; Write-Host "Ўчирилди: $lnk" } else { Write-Host "Ярлиқ топилмади" }
