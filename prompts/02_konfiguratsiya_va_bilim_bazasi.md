# 02. Конфигурация ва билим базаси (`config`, `python`, `node`)

1. `python setup/bootstrap.py run --only config` — `.env`, `cloudflare_keys.env`, `config/company.json` яратилади; `STUDIO_PASSPHRASE` ва 3 та Worker сири **тасодифий** ёзилади (экранга чиқмайди).
2. `config/company.json`: `company_name` (кўрсатилган: Moonlight AI), `description` ни эгадан **битта қисқа саволда** ол ва ёз. `consents` ни тегишли розилик олингунча `false` қолдир.
3. **Билим базаси (KB).** Агентлар фақат эга тасдиқлаган маълумотдан фойдаланади; нарх, ваъда, курс маълумотини ўйлаб топма.
   - `python -c "import sys;sys.path.insert(0,'src');from aico.real_data import ensure_real_data;ensure_real_data('real/data','policy/policy.json')"` — шаблонлар `real/data/` да.
   - Эгага **битта хабарда** сўра: компания нима қилади; хизмат/курслар (ном, давомийлик, аудитория; нарх фақат эга хоҳласа); бренд овози (сиз/сен, оҳанг); **тақиқланган ваъдалар** (масалан «даромадни кафолатлаш»); тасдиқ қоидаси (нима фақат эга тасдиғи билан чиқади).
   - Жавобларни `real/data/kb.json` га `status: "draft"` билан ёз, эгага ўқитиб, «ҳа» деса `approved` қил. `python tools/check_real_data.py` билан текшир.
4. `python setup/bootstrap.py run --only python` ва `--only node` (қотирилган `package-lock.json` дан `npm ci`).
