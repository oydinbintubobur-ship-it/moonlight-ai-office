# -*- coding: utf-8 -*-
"""Ҳамма автотестлар. Чиқиш коди 0 — ҳаммаси ўтди. Ташқи хизмат ва пул керак эмас."""
import os
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parents[1]
JOBS = [("10 асосий сценарий", ["run_scenarios.py"]), ("назоратларни бузиш (mutation)", ["tests/mutation_check.py"]),
        ("REAL режим хавфсизлиги", ["tests/real_mode_check.py"]), ("чидамлилик", ["tests/resilience_check.py"]),
        ("агентлар занжири", ["tests/test_office.py"]), ("ўрнатиш ва махфийлик", ["tests/test_setup.py"]),
        ("CEO суҳбат, сервер ўрнатувчи, backup", ["tests/test_student.py"])]
bad = []
for name, args in JOBS:
    r = subprocess.run([sys.executable, *args], cwd=str(R), capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONUTF8="1"), timeout=1500)
    print("%s %s" % ("✔" if r.returncode == 0 else "✖", name), flush=True)
    if r.returncode:
        bad.append(name); print((r.stdout + r.stderr)[-1500:])
print("ЖАМИ: %d/%d тўплам ўтди" % (len(JOBS) - len(bad), len(JOBS)))
sys.exit(1 if bad else 0)
