# Автоишга туширишни ўчиради (фақат юқоридаги ярлиқни ўчиради).
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'AI-Company-Panel (TEST).lnk'
if (Test-Path $lnk) { Remove-Item $lnk; Write-Host "Ўчирилди: $lnk" } else { Write-Host "Ярлиқ йўқ." }
