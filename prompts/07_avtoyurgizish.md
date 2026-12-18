# 07. Автоюргизиш (`autostart`)

Компьютер ёқилганда панел ва бот ўзи ишга тушиши учун скриптлар тайёр: `dashboard/start_moonlight.bat`, `dashboard/autostart_real_enable.ps1`, `dashboard/autostart_real_disable.ps1`.
Бу **тизим созламаси**, шунинг учун сен ишга туширма: эгага аниқ буйруқни бер (Windows):
```
powershell -ExecutionPolicy Bypass -File dashboard\autostart_real_enable.ps1
```
У фақат «Автозагрузка» папкасига битта ярлиқ қўяди (реестр/хизматлар ўзгармайди). Ўчириш: `autostart_real_disable.ps1`. macOS/Linux учун — эгага `launchd`/`systemd --user` намунасини ёзиб бер, ўзинг ўрнатма.
Эслатма: компьютер ўчиқ бўлса агентлар ишламайди; булут фақат навбат ва расписаниени юритади.
