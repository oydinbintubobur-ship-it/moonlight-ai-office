# -*- coding: utf-8 -*-
"""Ofis rasmlarini (aksiya: BEPUL, internetsiz, qo'shimcha dastursiz) kodda chizadi: real/avatars/<agent>.png va logo.png.
Faqat Python standart kutubxonasi (PNG o'zimiz yoziladi). Har xodim: robot yuzi + o'z rangi + o'z belgisi.
  python setup/avatar_gen.py            # hammasini chizadi (mavjudini qayta chizmaydi)
  python setup/avatar_gen.py --force"""
import math
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "real" / "avatars"
N = 384
COLORS = {"ceo": (246, 180, 40), "marketing": (236, 84, 140), "creator": (150, 98, 240), "seo": (40, 180, 160),
          "sales": (60, 190, 90), "it": (60, 140, 240), "qa": (240, 120, 60), "logo": (108, 123, 255)}


def sm(d):                       # SDF masofasidan yumshoq chekka (anti-aliasing)
    return max(0.0, min(1.0, 0.5 - d))


def circle(x, y, cx, cy, r): return math.hypot(x - cx, y - cy) - r
def rbox(x, y, cx, cy, hw, hh, r):
    qx, qy = abs(x - cx) - hw + r, abs(y - cy) - hh + r
    return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r


def seg(x, y, ax, ay, bx, by, r):
    px, py, dx, dy = x - ax, y - ay, bx - ax, by - ay
    t = max(0.0, min(1.0, (px * dx + py * dy) / (dx * dx + dy * dy or 1)))
    return math.hypot(px - dx * t, py - dy * t) - r


def tri(x, y, p):                # uchburchak (ichi manfiy)
    (x1, y1), (x2, y2), (x3, y3) = p
    def e(ax, ay, bx, by): return (x - ax) * (by - ay) - (y - ay) * (bx - ax)
    d = [e(x1, y1, x2, y2), e(x2, y2, x3, y3), e(x3, y3, x1, y1)]
    inside = all(v <= 0 for v in d) or all(v >= 0 for v in d)
    m = min(seg(x, y, *p[i], *p[(i + 1) % 3], 0) for i in range(3))
    return -m if inside else m


def glyph(role):
    """Belgi (o'ng-pastki burchakdagi doira ichida), SDF funksiyasi (x,y) -> masofa; markaz (0,0), radius ~ 40."""
    if role == "ceo":            # toj
        return lambda x, y: min(tri(x, y, [(-26, 18), (-26, -14), (-10, 4)]), tri(x, y, [(-12, 18), (0, -22), (12, 18)]), tri(x, y, [(26, 18), (26, -14), (10, 4)]), rbox(x, y, 0, 19, 27, 4, 2))
    if role == "marketing":      # nutq pufagi
        return lambda x, y: min(rbox(x, y, 0, -4, 26, 18, 9), tri(x, y, [(-14, 10), (-20, 28), (2, 12)]))
    if role == "creator":        # play
        return lambda x, y: tri(x, y, [(-14, -24), (-14, 24), (26, 0)])
    if role == "seo":            # lupa
        return lambda x, y: min(abs(circle(x, y, -5, -5, 17)) - 5, seg(x, y, 8, 8, 27, 27, 5))
    if role == "sales":          # tanga
        return lambda x, y: min(abs(circle(x, y, 0, 0, 24)) - 4, rbox(x, y, 0, 0, 5, 14, 2))
    if role == "it":             # < >
        return lambda x, y: min(seg(x, y, -8, -18, -24, 0, 4), seg(x, y, -24, 0, -8, 18, 4), seg(x, y, 8, -18, 24, 0, 4), seg(x, y, 24, 0, 8, 18, 4))
    if role == "qa":             # galochka
        return lambda x, y: min(seg(x, y, -22, 2, -7, 18, 5), seg(x, y, -7, 18, 24, -18, 5))
    return lambda x, y: 99


def pixel(role, x, y):
    c = COLORS[role]
    # fon: aylana, tepadan pastga gradient
    d = circle(x, y, N / 2, N / 2, N / 2 - 4)
    a = sm(d)
    if a <= 0:
        return (0, 0, 0, 0)
    k = y / N
    col = [min(255, int(c[i] * (1.15 - 0.45 * k))) for i in range(3)]
    if role == "logo":           # neytral emblema: markaz + 3 yo'ldosh (har kimniki, hech kimning brendi emas)
        col = [int(v * 0.35 + 20) for v in col]
        v = 0.0
        for sx, sy in ((0.5, 0.5), (0.5, 0.24), (0.27, 0.64), (0.73, 0.64)):
            v = max(v, sm(circle(x, y, N * sx, N * sy, N * (0.11 if sx == 0.5 and sy == 0.5 else 0.07))))
        for sx, sy in ((0.5, 0.24), (0.27, 0.64), (0.73, 0.64)):
            v = max(v, sm(seg(x, y, N * 0.5, N * 0.5, N * sx, N * sy, 3)))
        col = [int(col[i] * (1 - v) + 250 * v) for i in range(3)]
        return (*col, int(a * 255))
    # robot boshi
    head = rbox(x, y, N / 2, N * 0.52, N * 0.27, N * 0.22, 34)
    col = _mix(col, (245, 247, 255), sm(head))
    col = _mix(col, (90, 100, 150), sm(abs(head) - 3) * 0.5)
    for ex in (0.40, 0.60):                            # ko'zlar
        col = _mix(col, tuple(int(v * 0.55) for v in c), sm(circle(x, y, N * ex, N * 0.50, 17)))
        col = _mix(col, (255, 255, 255), sm(circle(x, y, N * ex + 5, N * 0.50 - 5, 5)))
    col = _mix(col, tuple(int(v * 0.55) for v in c), sm(seg(x, y, N * 0.42, N * 0.61, N * 0.58, N * 0.61, 4)))      # og'iz
    col = _mix(col, (245, 247, 255), sm(min(seg(x, y, N / 2, N * 0.30, N / 2, N * 0.20, 4), circle(x, y, N / 2, N * 0.18, 9))))   # antenna
    # belgi
    gx, gy, gr = N * 0.77, N * 0.77, 44
    col = _mix(col, (255, 255, 255), sm(circle(x, y, gx, gy, gr)))
    col = _mix(col, tuple(int(v * 0.7) for v in c), sm(abs(circle(x, y, gx, gy, gr)) - 3))
    g = glyph(role)(x - gx, y - gy)
    col = _mix(col, tuple(int(v * 0.75) for v in c), sm(g))
    return (*col, int(a * 255))


def _mix(a, b, t):
    return tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3))


def write_png(path, rows):
    raw = b"".join(b"\x00" + bytes(v for px in row for v in px) for row in rows)
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", N, N, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def generate(force=False, out=OUT, roles=None):
    made = []
    for role in roles or list(COLORS):
        p = Path(out) / (role + ".png")
        if p.exists() and not force:
            continue
        write_png(p, [[pixel(role, x + 0.5, y + 0.5) for x in range(N)] for y in range(N)])
        made.append(role)
    return made


if __name__ == "__main__":
    m = generate(force="--force" in sys.argv)
    print("chizildi:", ", ".join(m) if m else "hammasi bor", "->", OUT)
