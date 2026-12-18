@echo off
rem Moonlight AI: REAL панел (8778, 8791) ва Telegram бот. Компьютер ёқилганда ишга тушади. Хавфсиз: ҳеч нарса жойламайди.
cd /d "%~dp0.."
set PYTHONUTF8=1
set AICO_MODE=real
if not exist runtime mkdir runtime
start "Moonlight-panel" /min cmd /c "python dashboard\server.py --env real --mode llm --alias-port 8791 >> runtime\panel_real.log 2>&1"
timeout /t 8 /nobreak >nul
start "Moonlight-bot" /min cmd /c "python -c \"import sys; sys.path.insert(0,'src'); from aico import telegram_bot; telegram_bot.main(['x','run'])\" >> runtime\bot.log 2>&1"
