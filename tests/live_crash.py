# Ҳақиқий Claude билан: панел жараёнини иш ўртасида ўлдириб, қайта ишга тушириб, давом этишини текширади.
import json, re, subprocess, sys, time, urllib.request, os, signal
B="http://127.0.0.1:8777"
env=dict(os.environ, PYTHONUTF8="1")
def start():
    return subprocess.Popen([sys.executable,"dashboard/server.py","--mode","llm","--port","8777"],
        stdout=open("runtime_dash.log","a",encoding="utf-8"),stderr=subprocess.STDOUT,env=env)
def state(): return json.loads(urllib.request.urlopen(B+"/api/state").read())
def wait_up():
    for _ in range(40):
        try: return state()
        except Exception: time.sleep(0.5)
    raise SystemExit("панел очилмади")
def post(tok,p,b):
    r=urllib.request.Request(B+p,json.dumps(b).encode(),{"Content-Type":"application/json","X-CSRF-Token":tok})
    return json.loads(urllib.request.urlopen(r).read())
def tok(): return re.search(r'const CSRF = "([^"]+)"',urllib.request.urlopen(B+"/").read().decode()).group(1)
p=start(); s0=wait_up(); n_before=(s0["llm"] or {"calls":0})["calls"]
print("1. панел ишга тушди; олдинги LLM чақирувлар:",n_before, "; вазифалар:",[x["task_id"] for x in s0["parents"]])
post(tok(),"/api/tasks",{"text":"TEST-Курс А учун 10 кун ичида 8 та ариза йиғиш режаси, постларда нархи билан"})
# биринчи LLM чақируви тугаши билан ўлдирамиз (ишнинг ўртаси)
for _ in range(240):
    s=state()
    if s["llm"] and s["llm"]["calls"]>=n_before+1: break
    time.sleep(0.5)
p.kill(); p.wait()
print("2. ЖАРАЁН ЎЛДИРИЛДИ (компьютер ўчиши моделлаштирилди). LLM чақирувлар:", s["llm"]["calls"]-n_before)
time.sleep(1)
p=start(); s=wait_up()
print("3. панел қайта ишга тушди. Тикланган ишлар:", s["recovered"])
t0=time.time()
while time.time()-t0<400:
    s=state()
    if not s["busy"]: break
    time.sleep(2)
par=s["parents"][0]
print("4. ҳолат:",par["task_id"],par["status"],[(k["type"],k["status"],k["attempts"]) for k in par["kids"]])
print("   LLM чақирувлар (янги):", s["llm"]["calls"]-n_before, "; кэшдан:", 
      sum(1 for l in open("runtime/dashboard/llm_calls.jsonl",encoding="utf-8") if '"cached": true' in l))
print("   тасдиқ кутилмоқда:", [(a["approval_id"],a["action_type"]) for a in s["approvals"] if a["state"]=="pending"], "; чиқиш қутиси:", len(s["outbox"]))
t=tok()
r=post(t,"/api/report",{}); print("5. умумий ҳисобот cached=",r["cached"]); print(r["ceo_summary"])
r2=post(t,"/api/report",{}); print("6. иккинчи сўров cached=",r2["cached"])
p.kill()
