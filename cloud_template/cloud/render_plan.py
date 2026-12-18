# -*- coding: utf-8 -*-
"""Булутда (GitHub Actions) видео рендери: jobs/<ном>.json режасидан 9:16 MP4. Калит керак эмас, пуллик хизмат йўқ."""
import json, os, shutil, subprocess, sys

plan = json.load(open(sys.argv[1], encoding="utf-8"))
out = sys.argv[2]
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
props = os.path.abspath("out/props.json"); silent = os.path.abspath("out/silent.mp4")
os.makedirs("out", exist_ok=True)
json.dump({"hook": plan["hook"], "points": plan["points"], "cta": plan["cta"], "brand": os.environ.get("BRAND_NAME") or "AI Office"}, open(props, "w", encoding="utf-8"), ensure_ascii=False)
r = subprocess.run(["npx", "remotion", "render", "src/index.ts", "AutoReel", silent, "--props=" + props, "--concurrency=2"], cwd="creator/remotion")
if r.returncode: sys.exit("Remotion хатоси")
cuts = [3.55, 6.45, 9.35, 12.15]
gate = "+".join("between(t,%.2f,%.2f)" % (c, c + 0.4) for c in cuts)
fc = ("[1:a][2:a][3:a]amix=inputs=3:normalize=0,volume=0.45,tremolo=f=0.35:d=0.35[pad];"
      "[4:a]highpass=f=1800,volume='0.16*(%s)':eval=frame[wh];"
      "[pad][wh]amix=inputs=2:normalize=0,afade=t=in:d=0.8,afade=t=out:st=13.6:d=1.4[a]" % gate)
cmd = ["ffmpeg", "-y", "-v", "error", "-i", silent, "-f", "lavfi", "-t", "15", "-i", "sine=f=196", "-f", "lavfi", "-t", "15", "-i", "sine=f=247",
       "-f", "lavfi", "-t", "15", "-i", "sine=f=294", "-f", "lavfi", "-t", "15", "-i", "anoisesrc=c=pink:a=0.5", "-filter_complex", fc,
       "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", out]
if subprocess.run(cmd).returncode: sys.exit("FFmpeg хатоси")
print("тайёр:", out)
