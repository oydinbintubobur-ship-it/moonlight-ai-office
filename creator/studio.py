# -*- coding: utf-8 -*-
"""AI Creator: локал видео студия (Google Flow'сиз).

Фақат компьютернинг ўзида ишлайди: FFmpeg + ImageMagick (+ Python стандарт кутубхонаси).
Ҳеч қандай тармоқ, API ёки пуллик хизматга уланмайди. Кредит сарфламайди.
Remotion ҳозир ўрнатилмаган: ўрнатилса, capabilities() уни кўрсатади.

Командалар:
  python creator/studio.py capabilities
  python creator/studio.py estimate --kind cartoon2d --seconds 10 [--voice-chars 200] [--ai-model minimax-h3]
  python creator/studio.py cartoon --out real/content/out/ep1.mp4
  python creator/studio.py kenburns --image a.png --seconds 6 --out out.mp4
  python creator/studio.py carousel --json slides.json --out-dir out_dir [--story]
"""
import argparse
import json
import math
import os
import random
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "creator", "_cache")
FONT = "C:/Windows/Fonts/arialbd.ttf"
W, H, FPS = 1080, 1920, 30


def _which(name):
    return shutil.which(name)


def _run(args, **kw):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    if r.returncode != 0:
        raise RuntimeError("Буйруқ хато берди: %s\n%s" % (" ".join(map(str, args))[:200], r.stderr[-600:]))
    return r


# ------------------------------------------------------------------ имкониятлар ва нарх
# vidIQ нархлари (2026-12-17 ҳолати, 8 сониялик клип учун кредит). Бу тахминий жадвал, жонли қиймат эмас.
AI_VIDEO_CREDITS_8S = {
    "minimax-h3": 48, "veo-3.1-lite": 64, "flux-3.1-video": 56, "happywan": 112,
    "gemini-omni-flash": 136, "veo-3.1-fast": 136, "seedance-2-fast": 200,
    "seedance-2": 240, "seedance-2.5": 304, "kling-4.5": 320, "veo-3.1": 528,
}
AI_IMAGE_CREDITS = {"gpt_image_2_6": 12, "ideogram_4_6": 12, "nano_banana_3": 18,
                    "nano_banana_2_1": 18, "nano_banana_pro": 28}
ELEVEN_CHARS_LIMIT, ELEVEN_CHARS_USED = 30021, 11802   # 2026-12-17 ҳолати


def capabilities():
    """Нима бор, нима йўқ: ҳеч қандай тармоқ чақирувисиз."""
    remotion_local = os.path.exists(os.path.join(ROOT, "creator", "remotion", "node_modules", "remotion"))
    gem_env = [k for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY") if os.environ.get(k)]
    return {
        "ffmpeg": _which("ffmpeg"),
        "imagemagick": _which("magick"),
        "node": _which("node"),
        "remotion_ornatilgan": remotion_local,
        "gemini_cli": _which("gemini"),
        "gemini_api_kalit_muhitda": gem_env,
        "gemini_izoh": "Текширилди: фақат CLI ва муҳит ўзгарувчилари борлиги. API ЧАҚИРИЛМАДИ (рухсат йўқ).",
        "ai_video_generation": "Фақат пуллик (vidIQ кредити 20 та, 8с видео камида 48). Ҳозир мавжуд эмас.",
        "google_flow": "ИШЛАТИЛМАЙДИ ва уланмайди",
        "uslublar_tayyor": ["cartoon2d (персонажли 2D мультфильм)", "kenburns (расмдан анимация)",
                            "carousel/stories (расм слайдлар)",
                            "infografika (Remotion)", "motion graphics (Remotion)"],
        "uslublar_keyin": ["юморли ролик шаблонлари"],
    }


def estimate(kind, seconds, voice_chars=0, ai_model=None, ai_images=0, image_model="gpt_image_2_6"):
    """Тахминий кредит сарфи. Локал рендер = 0 кредит."""
    out = {"kind": kind, "seconds": seconds, "local_render_credits": 0, "items": []}
    total = 0
    if ai_model:
        per8 = AI_VIDEO_CREDITS_8S[ai_model]
        c = math.ceil(per8 * seconds / 8.0)
        out["items"].append({"nima": "AI видео (%s)" % ai_model, "kredit_vidiq": c,
                             "izoh": "8с нархидан пропорционал тахмин"})
        total += c
    if ai_images:
        c = AI_IMAGE_CREDITS[image_model] * ai_images
        out["items"].append({"nima": "AI расм x%d (%s)" % (ai_images, image_model), "kredit_vidiq": c})
        total += c
    if voice_chars:
        left = ELEVEN_CHARS_LIMIT - ELEVEN_CHARS_USED
        out["items"].append({"nima": "ElevenLabs овоз", "belgi": voice_chars,
                             "qoldiq_belgi": left, "yetadimi": voice_chars <= left})
    out["total_vidiq_credits"] = total
    out["vidiq_balans_2026-12-17"] = 20
    out["yetadimi_vidiq"] = total <= 20
    return out


# ------------------------------------------------------------------ рендер асослари
def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, k):
    k = max(0.0, min(1.0, k))
    ra, rb = _hex(a), _hex(b)
    return "#%02x%02x%02x" % tuple(int(ra[i] + (rb[i] - ra[i]) * k) for i in range(3))


def smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


class Canvas:
    """ImageMagick -draw буйруқлари рўйхати."""

    def __init__(self):
        self.a = []

    def _fill(self, c):
        self.a += ["-fill", c, "-stroke", "none"]

    def circle(self, c, x, y, r):
        self._fill(c)
        self.a += ["-draw", "circle %.1f,%.1f %.1f,%.1f" % (x, y, x + r, y)]

    def ellipse(self, c, x, y, rx, ry):
        self._fill(c)
        self.a += ["-draw", "ellipse %.1f,%.1f %.1f,%.1f 0,360" % (x, y, rx, ry)]

    def rect(self, c, x0, y0, x1, y1):
        self._fill(c)
        self.a += ["-draw", "rectangle %.1f,%.1f %.1f,%.1f" % (x0, y0, x1, y1)]

    def rrect(self, c, x0, y0, x1, y1, r):
        self._fill(c)
        self.a += ["-draw", "roundrectangle %.1f,%.1f %.1f,%.1f %d,%d" % (x0, y0, x1, y1, r, r)]

    def line(self, c, x1, y1, x2, y2, w):
        self.a += ["-fill", "none", "-stroke", c, "-strokewidth", str(w),
                   "-draw", "stroke-linecap round line %.1f,%.1f %.1f,%.1f" % (x1, y1, x2, y2), "-stroke", "none"]

    def poly(self, c, pts, w=None):
        d = "stroke-linecap round stroke-linejoin round polyline " + " ".join("%.1f,%.1f" % p for p in pts)
        self.a += ["-fill", "none", "-stroke", c, "-strokewidth", str(w or 8), "-draw", d, "-stroke", "none"]

    def arc(self, c, x0, y0, x1, y1, a0, a1, w):
        self.a += ["-fill", "none", "-stroke", c, "-strokewidth", str(w),
                   "-draw", "arc %.1f,%.1f %.1f,%.1f %d,%d" % (x0, y0, x1, y1, a0, a1), "-stroke", "none"]

    def overlay(self, png, x, y):
        self.a += [png, "-gravity", "northwest", "-geometry", "+%d+%d" % (x, y), "-composite"]


_TEXT = {}


def _brand_name():
    """Компания номи (config/company.json) — видеодаги белги ўқувчининг ўз номи бўлади."""
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
        from aico import brand
        return brand.COMPANY
    except Exception:
        return "AI Office"


def text_png(key, text, size=64, color="white", width=900, bg="#0b0e2a", pad=26):
    """Матнни PNG га ёзади (UTF-8, кирилл). Қайтаради: (йўл, кенглик, баландлик)."""
    if key in _TEXT:
        return _TEXT[key]
    os.makedirs(CACHE, exist_ok=True)
    txt = os.path.join(CACHE, key + ".txt")
    png = os.path.join(CACHE, key + ".png")
    with open(txt, "w", encoding="utf-8") as f:
        f.write(text)
    args = ["magick", "-background", bg, "-fill", color, "-font", FONT, "-pointsize", str(size),
            "-gravity", "center", "-size", "%dx" % width, "caption:@" + txt]
    if pad:
        args += ["-bordercolor", bg, "-border", str(pad)]
    args += [png]
    _run(args)
    r = _run(["magick", "identify", "-format", "%w %h", png])
    w, h = map(int, r.stdout.split())
    _TEXT[key] = (png, w, h)
    return _TEXT[key]


def _center_x(w, total=W):
    return (total - w) // 2


# ------------------------------------------------------------------ 2D мультфильм: «Ухлай олмаган робот»
def _stars():
    rnd = random.Random(7)
    return [(rnd.randint(40, 1040), rnd.randint(40, 900), rnd.random() * 6) for _ in range(30)]


STARS = _stars()


def cartoon_frame(i, tx):
    """Битта кадр учун ImageMagick буйруқ рўйхатини қайтаради. tx: матн PNG лар."""
    t = i / FPS
    dawn = smooth((t - 8.3) / 1.0)
    top, bot = mix("#0a1030", "#ff9d6c", dawn), mix("#2b2f72", "#ffe3a3", dawn)
    base = ["-size", "%dx%d" % (W, H), "gradient:%s-%s" % (top, bot)]
    c = Canvas()

    # юлдузлар
    if dawn < 0.95:
        for k, (x, y, ph) in enumerate(STARS):
            r = 3 + 2.2 * math.sin(t * 4 + ph)
            c.circle(mix("#ffffff", top, dawn), x, y, max(1.5, r))
    # ой (ботади) ва қуёш (чиқади)
    c.circle(mix("#f4f1d0", top, dawn), 860, 320 + dawn * 700, 120)
    c.circle(mix("#dcd7a8", top, dawn), 830, 290 + dawn * 700, 24)
    c.circle(mix("#dcd7a8", top, dawn), 900, 350 + dawn * 700, 16)
    if dawn > 0.02:
        sy = 1500 - 880 * dawn
        c.circle("#ffd98a", 820, sy, 235)
        c.circle("#fff1a8", 820, sy, 175)
    # пол ва кароват
    c.rect(mix("#2a2760", "#8a5a44", dawn), 0, 1400, W, H)
    c.rrect(mix("#5b4fc4", "#8f7ad8", dawn), 110, 1280, 970, 1620, 50)
    c.rrect("#efeaff", 150, 1225, 430, 1340, 40)

    # робот
    by = 8 * math.sin(t * 2.5)
    err = 6.2 <= t < 8.4
    hx = 7 * math.sin(t * 40) if err else 0
    happy = t >= 8.4
    dizzy = 2.5 <= t < 6.2

    # қўллар
    if err:
        c.line("#9fb4ff", 410 + hx, 1070 + by, 300 + hx, 880 + by + 12 * math.sin(t * 20), 38)
        c.line("#9fb4ff", 670 + hx, 1070 + by, 780 + hx, 880 + by + 12 * math.cos(t * 20), 38)
    elif dizzy:
        c.line("#9fb4ff", 410, 1070 + by, 345, 880 + by, 38)
        c.line("#9fb4ff", 670, 1070 + by, 735, 880 + by, 38)
    else:
        c.line("#9fb4ff", 405, 1070 + by, 335, 1250 + by, 38)
        c.line("#9fb4ff", 675, 1070 + by, 745, 1250 + by, 38)
    # тана
    c.rrect("#9fb4ff", 400 + hx, 1020 + by, 680 + hx, 1380 + by, 60)
    c.circle(mix("#7cf0c9", "#ff5d6c", 1 if err else 0), 540 + hx, 1140 + by, 28 + 4 * math.sin(t * 6))
    # бош
    ball = "#ff5d6c" if (err and int(t * 8) % 2 == 0) else "#ffd93d"
    c.line("#cfd6ff", 540 + hx, 722 + by, 540 + hx, 650 + by, 14)
    c.circle(ball, 540 + hx, 634 + by, 24)
    c.circle("#9fb4ff", 352 + hx, 870 + by, 28)
    c.circle("#9fb4ff", 728 + hx, 870 + by, 28)
    c.rrect("#c9d6ff", 360 + hx, 720 + by, 720 + hx, 1020 + by, 80)
    c.rrect("#12163a", 408 + hx, 770 + by, 672 + hx, 975 + by, 44)
    for ex in (490, 590):
        cx, cy = ex + hx, 860 + by
        if err:
            c.line("#ff5d6c", cx - 26, cy - 26, cx + 26, cy + 26, 12)
            c.line("#ff5d6c", cx - 26, cy + 26, cx + 26, cy - 26, 12)
        elif happy:
            c.arc("#ffffff", cx - 34, cy - 14, cx + 34, cy + 34, 190, 350, 12)
        else:
            blink = (t % 1.7) < 0.12
            ry = 5 if blink else 40
            c.ellipse("#ffffff", cx, cy, 40, ry)
            if not blink:
                if dizzy:
                    a = t * 14 + (0 if ex == 490 else 2)
                    c.circle("#12163a", cx + 20 * math.cos(a), cy + 20 * math.sin(a), 14)
                else:
                    c.circle("#12163a", cx + 8 * math.sin(t * 3), cy + 5 * math.cos(t * 2), 16)
    # оғиз
    if err:
        pts = [(500 + hx + 16 * k, 935 + by + (10 if k % 2 else -10)) for k in range(6)]
        c.poly("#ff5d6c", pts, 8)
    elif happy:
        c.arc("#7cf0c9", 500, 890 + by, 580, 950 + by, 20, 160, 9)
    elif dizzy:
        c.ellipse("#7cf0c9", 540, 935 + by, 16, 20)
    else:
        c.line("#7cf0c9", 515, 935 + by, 565, 935 + by, 9)

    # тутун
    if err:
        for k in range(5):
            age = (t * 1.6 + k * 0.2) % 1.0
            c.circle("#d9dbe8", 540 + hx + (k - 2) * 20 * age, 610 - age * 300, 14 + 34 * age)

    # қўй сакраши
    if 2.6 <= t < 7.6:
        for k in range(9):
            p = (t - (2.6 + 0.55 * k)) / 1.7
            if 0 <= p <= 1:
                x = -90 + p * 1260
                y = 520 - 120 * abs(math.sin(p * 2 * math.pi))
                wig = 10 * math.sin(p * 40)
                for lx in (-34, -12, 14, 36):
                    c.line("#2d2d3a", x + lx, y + 36, x + lx + wig * (1 if lx % 2 else -1) * 0.4, y + 74, 11)
                c.ellipse("#f5f5f7", x, y, 62, 44)
                for bx, by2, br in ((-34, -30, 28), (0, -42, 31), (34, -30, 28)):
                    c.circle("#f5f5f7", x + bx, y + by2, br)
                c.ellipse("#2d2d3a", x + 66, y - 8, 26, 28)
                c.circle("#ffffff", x + 72, y - 14, 5)

    # кароват устидаги ёпинчиқ (робот оёғини ёпади)
    c.rrect("#ff7b9c", 430 + 0, 1330, 965, 1610, 50)
    c.line("#ffb3c7", 470, 1400, 925, 1400, 12)
    c.line("#ffb3c7", 470, 1470, 925, 1470, 12)

    # матн қатламлари
    def put(key, y):
        p, w, h = tx[key]
        c.overlay(p, _center_x(w), y)

    if 0.2 <= t < 2.6:
        put("hook", 150)
    if 2.6 <= t < 6.2:
        n = min(5, int((t - 2.6) / 0.6))
        put("c%d" % n, 190)
    if 6.2 <= t < 8.4:
        put("err", 190)
    if t >= 8.5:
        put("punch", 190)
        if t >= 8.6:
            p, w, h = tx["zzz"]
            c.overlay(p, 700, int(780 - (t - 8.6) * 90))
    if t >= 9.0:
        put("next", 1700)
    put("brand", 1800)
    return ["magick"] + base + c.a


def _prepare_texts():
    tx = {}
    tx["hook"] = text_png("hook", "Робот бир кечада ухлай олмади…", 62, "white", 900)
    for n, s in enumerate(["1 қўй", "2 қўй", "3 қўй", "100 қўй", "1 000 000 қўй", "…?!"]):
        tx["c%d" % n] = text_png("c%d" % n, s, 76, "#fff4b0", 700, "#2b2f72")
    tx["err"] = text_png("err", "ХАТО: ҳисоб тугамади!", 66, "white", 900, "#c62839")
    tx["punch"] = text_png("punch", "Ухлаш — ўчириш тугмаси эмас.", 62, "#2a2760", 900, "#ffffff")
    tx["zzz"] = text_png("zzz", "Z z z", 90, "#2a2760", 300, "none", 0)
    tx["next"] = text_png("next", "2-серия: тез кунда", 46, "white", 700, "#14183c", 18)
    tx["brand"] = text_png("brand", _brand_name(), 40, "#ffffff", 420, "#14183c", 14)
    return tx


def _audio_inputs():
    """(freq, start, dur, vol) рўйхати: фақат FFmpeg синтези (бепул, локал)."""
    notes = []
    for k, f in enumerate((523, 659, 784, 659, 523)):          # ухлатиш куйи
        notes.append((f, 0.3 + 0.45 * k, 0.5, 0.22))
    for k in range(6):                                          # санаш тикслари
        notes.append((600 + 90 * k, 2.6 + 0.6 * k, 0.12, 0.30))
    notes += [(110, 6.2, 0.8, 0.35), (117, 6.2, 0.8, 0.30), (880, 6.2, 0.1, 0.2)]   # хато сигнали
    for k, f in enumerate((1047, 1319, 1568)):                  # тонг қўнғироғи
        notes.append((f, 8.5 + 0.2 * k, 0.6, 0.25))
    notes.append((330, 9.3, 0.6, 0.15))
    return notes


def make_cartoon(out_path, seconds=10):
    out_path = os.path.abspath(os.path.join(ROOT, out_path)) if not os.path.isabs(out_path) else out_path
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    frames_dir = os.path.join(CACHE, "frames")
    shutil.rmtree(frames_dir, ignore_errors=True)
    os.makedirs(frames_dir, exist_ok=True)
    tx = _prepare_texts()
    n = int(seconds * FPS)

    def job(i):
        _run(cartoon_frame(i, tx) + [os.path.join(frames_dir, "f%04d.png" % i)])
        return i

    with ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) - 1)) as ex:
        list(ex.map(job, range(n)))

    notes = _audio_inputs()
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(frames_dir, "f%04d.png")]
    flt = []
    for k, (f, st, du, vol) in enumerate(notes):
        cmd += ["-f", "lavfi", "-t", "%.2f" % du, "-i", "sine=frequency=%d:sample_rate=44100" % f]
        ms = int(st * 1000)
        flt.append("[%d:a]afade=t=in:d=0.01,afade=t=out:st=%.2f:d=%.2f,volume=%.2f,adelay=%d|%d[a%d]"
                   % (k + 1, max(0, du - 0.08), 0.08, vol, ms, ms, k))
    flt.append("%samix=inputs=%d:normalize=0,volume=3.0,apad,atrim=0:%d[aout]" % ("".join("[a%d]" % k for k in range(len(notes))), len(notes), seconds))
    cmd += ["-filter_complex", ";".join(flt), "-map", "0:v", "-map", "[aout]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "128k", "-t", str(seconds), "-movflags", "+faststart", out_path]
    _run(cmd)
    return out_path


# ------------------------------------------------------------------ расмдан анимация (реалистик видео учун: Ken Burns)
def kenburns(image, seconds, out_path, zoom_to=1.25):
    """Мавжуд расмдан 9:16 MP4 (секин яқинлашиш). AI видео генерацияси ЭМАС: фақат камера ҳаракати."""
    out_path = out_path if os.path.isabs(out_path) else os.path.join(ROOT, out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    frames = int(seconds * FPS)
    vf = ("scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
          "zoompan=z='min(1+(%f-1)*on/%d,%f)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=%dx%d:fps=%d,format=yuv420p"
          % (zoom_to, frames, zoom_to, frames, W, H, FPS))
    _run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", image, "-vf", vf,
          "-t", str(seconds), "-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", out_path])
    return out_path


# ------------------------------------------------------------------ карусель ва stories слайдлари
def carousel(slides, out_dir, story=False, colors=("#1c2160", "#6b3fa0")):
    """slides: [{'title':..., 'body':...}, ...]. Карусель 1080x1350, story 1080x1920. PNG чиқаради."""
    out_dir = out_dir if os.path.isabs(out_dir) else os.path.join(ROOT, out_dir)
    os.makedirs(out_dir, exist_ok=True)
    h = 1920 if story else 1350
    files = []
    for n, s in enumerate(slides, 1):
        tp = text_png("sl%d_t_%d" % (n, h), s["title"], 78, "white", 880, "none", 0)
        bp = text_png("sl%d_b_%d" % (n, h), s.get("body", " "), 52, "#e6e9ff", 880, "none", 0)
        fp = text_png("sl%d_n_%d" % (n, h), "%d/%d" % (n, len(slides)), 40, "#ffffffb0", 200, "none", 0)
        out = os.path.join(out_dir, "slide_%02d.png" % n)
        a = ["magick", "-size", "1080x%d" % h, "gradient:%s-%s" % colors,
             tp[0], "-gravity", "northwest", "-geometry", "+100+%d" % int(h * 0.22), "-composite",
             bp[0], "-gravity", "northwest", "-geometry", "+100+%d" % (int(h * 0.22) + tp[2] + 50), "-composite",
             fp[0], "-gravity", "southeast", "-geometry", "+60+60", "-composite", out]
        _run(a)
        files.append(out)
    return files


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("capabilities")
    e = sub.add_parser("estimate")
    e.add_argument("--kind", default="cartoon2d")
    e.add_argument("--seconds", type=float, default=10)
    e.add_argument("--voice-chars", type=int, default=0)
    e.add_argument("--ai-model")
    e.add_argument("--ai-images", type=int, default=0)
    c = sub.add_parser("cartoon")
    c.add_argument("--out", default="real/content/out/ep1_robot_10s.mp4")
    k = sub.add_parser("kenburns")
    k.add_argument("--image", required=True)
    k.add_argument("--seconds", type=float, default=6)
    k.add_argument("--out", required=True)
    s = sub.add_parser("carousel")
    s.add_argument("--json", required=True)
    s.add_argument("--out-dir", required=True)
    s.add_argument("--story", action="store_true")
    a = ap.parse_args()
    if a.cmd == "capabilities":
        print(json.dumps(capabilities(), ensure_ascii=False, indent=2))
    elif a.cmd == "estimate":
        print(json.dumps(estimate(a.kind, a.seconds, a.voice_chars, a.ai_model, a.ai_images), ensure_ascii=False, indent=2))
    elif a.cmd == "cartoon":
        print(make_cartoon(a.out))
    elif a.cmd == "kenburns":
        print(kenburns(a.image, a.seconds, a.out))
    elif a.cmd == "carousel":
        with open(a.json, encoding="utf-8") as f:
            print("\n".join(carousel(json.load(f), a.out_dir, a.story)))


if __name__ == "__main__":
    sys.exit(main())
