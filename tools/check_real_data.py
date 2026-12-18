# -*- coding: utf-8 -*-
"""REAL маълумотларини текширади (ўзгартирмайди). Ишга тушириш: python tools/check_real_data.py [папка]"""
import json, os, sys
from pathlib import Path
os.environ["AICO_MODE"] = "real"
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from aico.real_data import validate_real_data  # noqa: E402
d = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "real" / "data"
r = validate_real_data(d)
print(json.dumps(r, ensure_ascii=False, indent=2))
print("\nМаркетинг учун тайёр:", r["ready_marketing"], "| Сотув учун тайёр:", r["ready_sales"])
for x in r.get("need_for_marketing", []):
    print("  керак:", x)
sys.exit(1 if r["errors"] else 0)
