# ФАҚАТ СИЗ ўзингиз ишга туширсангиз ишлайди. Мен (Claude) буни ишга туширмадим.
# Нима қилади: Windows "Автозагрузка" папкасига битта ярлиқ қўяди (start_moonlight.bat). Реестр, хизматлар ўзгармайди.
# Ўчириш: autostart_real_disable.ps1
$startup = [Environment]::GetFolderPath('Startup')
$bat = Join-Path $PSScriptRoot 'start_moonlight.bat'
$lnk = Join-Path $startup 'Moonlight-AI-Office.lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = $bat
$s.WorkingDirectory = (Split-Path $PSScriptRoot -Parent)
$s.WindowStyle = 7
$s.Description = 'Moonlight AI Office: панел + бот (локал)'
$s.Save()
Write-Host "Ярлиқ яратилди: $lnk"
