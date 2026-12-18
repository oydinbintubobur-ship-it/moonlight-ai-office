@echo off
rem AI компания ТЕСТ панелини ишга туширади (127.0.0.1:8777). Windows созламаларига тегмайди.
cd /d "%~dp0.."
set PYTHONUTF8=1
if not exist runtime mkdir runtime
python dashboard\server.py --mode llm --port 8777 >> runtime\panel.log 2>&1
