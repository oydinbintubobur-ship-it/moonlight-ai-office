# ФАҚАТ СИЗ ўзингиз ишга туширсангиз ишлайди. Мен (Claude) буни ишга туширмадим.
# Нима қилади: Windows "Автозагрузка" (Startup) папкасига битта ярлиқ қўяди. Бошқа ҳеч нарсага тегмайди
# (реестр, режалаштирувчи, хизматлар ўзгармайди). Ўчириш: autostart_disable.ps1
$startup = [Environment]::GetFolderPath('Startup')
$bat = Join-Path $PSScriptRoot 'start_panel.bat'
$lnk = Join-Path $startup 'AI-Company-Panel (TEST).lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = $bat
$s.WorkingDirectory = (Split-Path $PSScriptRoot -Parent)
$s.WindowStyle = 7   # кичик ойна
$s.Description = 'AI компания ТЕСТ панели (локал, 127.0.0.1)'
$s.Save()
Write-Host "Ярлиқ яратилди: $lnk"
