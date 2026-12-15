#!/usr/bin/env python3
"""Sveže slike s trenutnimi cenami: og.png (predogled ob deljenju povezave),
danes.png (bencin 95) in danes-dizel.png (pokončni grafiki za medije in deljenje).

Uporaba: python3 og.py [mapa]   (privzeto trenutna mapa; rabi stations.json, meta.json, geo.json, fonts/)
"""
import datetime as dt
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib import TTFont

D = (sys.argv[1] if len(sys.argv) > 1 else ".").rstrip("/") + "/"
FONTS = {w: [(ImageFont.truetype(f"{D}fonts/archivo-{s}-{w}.ttf", 10), set(TTFont(f"{D}fonts/archivo-{s}-{w}.ttf").getBestCmap()))
             for s in ("latin", "latin-ext")] for w in (500, 800)}
INK, MUT, GO, HOT, BG, SOFT, LINE, NEU = (20, 20, 20), (107, 107, 104), (18, 128, 92), (209, 67, 43), (255, 255, 255), (244, 244, 242), (227, 227, 223), (196, 196, 190)
URL = "mitjagodnic.github.io/goriva-zemljevid"
geo = json.load(open(D + "geo.json"))
st = json.load(open(D + "stations.json"))
meta = json.load(open(D + "meta.json"))
F = lambda v: f"{v:.3f}".replace(".", ",")


def local(ts):
    t = dt.datetime.fromisoformat((ts or meta["built"]).replace("Z", "+00:00"))
    try:
        from zoneinfo import ZoneInfo
        t = t.astimezone(ZoneInfo("Europe/Ljubljana"))
    except Exception:
        t = t + dt.timedelta(hours=1)
    return f"{t.day}. {t.month}. {t.year} ob {t.hour}.{t.minute:02d}"


WHEN = local(meta.get("snap"))


def fnt(ch, size, w):
    return next((f for f, cm in FONTS[w] if ord(ch) in cm), FONTS[w][0][0]).font_variant(size=int(size))


def width(s, size, w=800):
    return sum(fnt(c, size, w).getlength(c) for c in s)


def text(d, xy, s, size, w=800, fill=INK):
    x, y = xy
    for ch in s:
        f = fnt(ch, size, w)
        d.text((x, y), ch, font=f, fill=fill)
        x += f.getlength(ch)
    return x


def fit(s, size, w, maxw):
    if width(s, size, w) <= maxw:
        return s
    while s and width(s + "…", size, w) > maxw:
        s = s[:-1]
    return s.rstrip(" -,") + "…"


def stats(fuel):
    xs = [s for s in st if s["p"].get(fuel)]
    off = [s["p"][fuel] for s in xs if not s.get("m")]
    lo = min(xs, key=lambda s: (s["p"][fuel], s.get("m", 0)))
    hi = max(xs, key=lambda s: s["p"][fuel])
    avg = sum(off) / len(off) if off else None
    return xs, lo, hi, avg


def where(s):
    n = s["n"]
    return n if s.get("t", "").split(" - ")[0].lower() in n.lower() else f"{n}, {s['t'].split(' - ')[0]}"


def slovenia(d, mx, my, mw, fuel, label=True):
    """Obris Slovenije s servisi, obarvanimi glede na povprečje zunaj avtocest."""
    xs, lo, hi, avg = stats(fuel)
    x0, x1, y0, y1 = 13.33, 16.65, 45.39, 46.9
    mh = mw * (y1 - y0) / ((x1 - x0) * 0.695)
    P = lambda a, b: (mx + (a - x0) / (x1 - x0) * mw, my + (y1 - b) / (y1 - y0) * mh)
    s_ = mw / 600
    for f in geo["features"]:
        if f["properties"]["c"] != "si":
            continue
        g = f["geometry"]
        for poly in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            d.polygon([P(*c) for c in poly[0]], fill=SOFT, outline=(180, 180, 176), width=max(2, int(3 * s_)))
    # pod povprečjem / nad povprečjem za vsaj pol centa; ostali nevtralni
    for x in sorted(xs, key=lambda x: -x["p"][fuel]):
        dd = x["p"][fuel] - avg
        col = GO if dd < -0.005 else HOT if dd > 0.005 else NEU
        cx, cy = P(x["lo"], x["la"])
        r = (7 if col != NEU else 5) * s_
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col, outline=BG, width=max(1, int(2 * s_)))
    if label:
        cx, cy = P(lo["lo"], lo["la"])
        lab, fs = F(lo["p"][fuel]), 34 * s_
        tw = width(lab, fs)
        cx = min(max(cx, mx + tw / 2 + 20 * s_), mx + mw - tw / 2 - 20 * s_)
        d.rounded_rectangle([cx - tw / 2 - 14 * s_, cy - 66 * s_, cx + tw / 2 + 14 * s_, cy - 16 * s_], radius=int(12 * s_), fill=GO)
        d.polygon([(cx - 9 * s_, cy - 17 * s_), (cx + 9 * s_, cy - 17 * s_), (cx, cy - 6 * s_)], fill=GO)
        text(d, (cx - tw / 2, cy - 63 * s_), lab, fs, 800, BG)
    return my + mh


def pill(d, x, y, s):
    fs = 30 * s
    w = width(URL, fs, 500)
    d.rounded_rectangle([x, y, x + w + 60 * s, y + 74 * s], radius=int(37 * s), fill=INK)
    text(d, (x + 30 * s, y + 18 * s), URL, fs, 500, BG)


def og():
    S = 2
    W, H = 1200 * S, 630 * S
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    slovenia(d, 560 * S, 130 * S, 600 * S, "95")
    m = 70 * S
    text(d, (m, 64 * S), "Kje natočiti", 80 * S)
    text(d, (m, 154 * S), "najceneje?", 80 * S, 800, GO)
    y = 288 * S
    for fuel, name in (("95", "Bencin 95"), ("dizel", "Dizel")):
        xs, lo, hi, avg = stats(fuel)
        x = text(d, (m, y), name + " od ", 38 * S, 500, MUT)
        text(d, (x, y - 4 * S), F(lo["p"][fuel]) + " €", 44 * S, 800, GO)
        text(d, (m, y + 54 * S), fit(where(lo), 24 * S, 500, 470 * S), 24 * S, 500, MUT)
        y += 104 * S
    text(d, (m, y + 2 * S), f"Vseh {len(st)} servisov · stanje {WHEN}", 22 * S, 500, MUT)
    pill(d, m, 530 * S, S * 0.8)
    im.resize((1200, 630), Image.LANCZOS).save(D + "og.png")


def portrait(fuel, name, out):
    S = 2
    W, H = 1080 * S, 1350 * S
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    m = 72 * S
    xs, lo, hi, avg = stats(fuel)
    text(d, (m, 80 * S), "Kje natočiti", 80 * S)
    text(d, (m, 172 * S), "najceneje?", 80 * S, 800, GO)
    text(d, (m, 292 * S), f"{name} · stanje {WHEN}", 34 * S, 500, MUT)
    bottom = slovenia(d, 230 * S, 400 * S, 620 * S, fuel)
    rows = [("↓", GO, "Najceneje v Sloveniji ta hip", where(lo), F(lo["p"][fuel])),
            ("Ø", SOFT, "Povprečje zunaj avtocest", f"{sum(1 for x in xs if not x.get('m'))} servisov", F(avg)),
            ("↑", HOT, "Najdražje" + (", na avtocesti" if hi.get("m") else ""), where(hi), F(hi["p"][fuel]))]
    s, x, y, w = S * 0.82, m, bottom + 34 * S, W - 2 * m
    rh = int(118 * s)
    d.rounded_rectangle([x, y, x + w, y + rh * 3 + 24 * s], radius=int(28 * s), fill=BG, outline=LINE, width=2 * S)
    for i, (ic, col, k, n, p) in enumerate(rows):
        yy = y + 12 * s + i * rh
        if i:
            d.line([x + 24 * s, yy, x + w - 24 * s, yy], fill=LINE, width=2 * S)
        r = 30 * s
        cx, cy = x + 24 * s + r, yy + rh / 2
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
        text(d, (cx - width(ic, 30 * s) / 2, cy - 21 * s), ic, 30 * s, 800, BG if col != SOFT else INK)
        tx = cx + r + 22 * s
        text(d, (tx, yy + 22 * s), k, 25 * s, 500, MUT)
        text(d, (tx, yy + 56 * s), fit(n, 31 * s, 800, w - (tx - x) - 200 * s), 31 * s, 800)
        pw = width(p, 44 * s)
        text(d, (x + w - 28 * s - pw, yy + 34 * s), p, 44 * s, 800, GO if col == GO else HOT if col == HOT else INK)
    end = y + rh * 3 + 24 * s
    pill(d, m, end + 26 * S, S * 0.9)
    gap = round((hi["p"][fuel] - lo["p"][fuel]) * 100)
    t = f"Razlika do {gap} c/l"
    text(d, (W - m - width(t, 28 * S, 500), end + 46 * S), t, 28 * S, 500, MUT)
    im.resize((1080, 1350), Image.LANCZOS).save(D + out)


og()
portrait("95", "Bencin 95", "danes.png")
portrait("dizel", "Dizel", "danes-dizel.png")
print("slike:", WHEN)
