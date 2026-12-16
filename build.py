#!/usr/bin/env python3
"""Zgradi data.json za zemljevid cen goriv iz zrcala goriva.si (github.com/stefanb/goriva-data).

Uporaba:  python3 build.py <mapa_zrcala> <izhodna_mapa> [live.json]
Zrcalo da zgodovino; live.json (iz fetch.py) da trenutne cene, če je na voljo.
Samo standardna knjižnica. Isti skript uporablja tudi GitHub Action za samodejno osveževanje.
"""
import csv, json, re, sys, statistics, datetime as dt
from collections import defaultdict, Counter
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else "goriva-data")
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else ".")
LIVE = Path(sys.argv[3]) if len(sys.argv) > 3 else None

# Zadnja regulirana cena zunaj avtocest (velja do torka, 15. 12. 2026; vir: RTV SLO, 14. 12. 2026)
REF = {"95": 1.523, "dizel": 1.669, "date": "2026-12-15"}
TREND_FROM = "2025-07-01"
# Okno, v katerem so bile cene zunaj AC regulirane: servis, ki je bil tedaj krepko nad
# regulirano ceno, je servis na avtocesti ali hitri cesti.
MW_WINDOW = ("2026-12-15", "2026-12-15")
FUELS = [["95", "Bencin 95"], ["dizel", "Dizel"], ["100", "Bencin 100"], ["dizel-premium", "Dizel premium"],
         ["avtoplin-lpg", "Avtoplin"], ["KOEL", "Kurilno olje"], ["98", "Bencin 98"], ["hvo", "HVO"], ["cng", "CNG"]]
BRANDS = {1: "Petrol", 2: "MOL", 3: "M Energija", 4: "MOL", 5: "Shell", 6: "Eko Nafta", 7: "Logo",
          10: "Butan plin", 12: "INA", 13: "FE Trading", 16: "Agas", 17: "Hojnik", 19: "Logo",
          29: "Mi oskrba", 31: "Istrabenz plini", 32: "Energetski center"}
UPPER = {"MOL", "BS", "AC", "HC", "INA", "OMV", "LPG", "CNG", "II", "III", "IC", "OIC", "BTC", "PE", "D.O.O.", "MOM"}


def ok(p):
    return p is not None and 0.5 <= p <= 4.0


LOWER = {"cesta", "cesti", "ulica", "ul.", "c.", "trg", "pot", "nabrežje", "naselje", "in", "pri", "na", "ob", "v", "pod",
         "nad", "za", "januarja", "februarja", "marca", "aprila", "maja", "junija", "julija", "avgusta", "septembra",
         "oktobra", "novembra", "decembra"}


def nice(s):
    s = (s or "").strip()
    if not s:
        return s
    out = []
    for k, w in enumerate(s.split(" ")):
        if s == s.upper():
            roman = re.fullmatch(r"[IVXLC]{2,}\.?|[IVXLC]+\.", w) is not None
            w = w if (w.upper() in UPPER or roman) else w[:1] + w[1:].lower()
        if k and w.lower() in LOWER and not (out and out[-1].endswith(("-", "/"))):
            w = w.lower()
        out.append(w)
    return " ".join(out)


def brand_name(pk, raw):
    if pk in BRANDS:
        return BRANDS[pk]
    n = re.sub(r",?\s*(d\.o\.o\.|d\.d\.|s\.p\.)\s*$", "", raw or "", flags=re.I).strip(" ,")
    return nice(n) if n.isupper() else n


def read_csv(p):
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


search = json.load(open(SRC / "data/search.json"))["results"]
franch = {f["pk"]: brand_name(f["pk"], f["name"]) for f in json.load(open(SRC / "data/franchise.json"))}
snaps = read_csv(SRC / "history/snapshots.csv")
snap_ts = snaps[-1]["ts"] if snaps else None
# cene v zrcalu (za izračun spremembe, če so trenutne cene novejše)
mirror_now = {(s["pk"], f): v for s in search for f, v in (s.get("prices") or {}).items() if v is not None}
live = False
if LIVE and LIVE.exists():
    try:
        L = json.load(open(LIVE))
        if len(L.get("results", [])) >= 300:
            search, snap_ts, live = L["results"], L["ts"], True
    except Exception as e:
        print(f"live.json ni uporaben: {e}", file=sys.stderr)

# kraj iz uradnega naslova (GURS): "..., 5000 Nova Gorica"
town, zip_town, gurs = {}, {}, {}
GEO = next((p for p in (SRC / "geo/stations_geocoded.csv", SRC / "history/stations_geocoded.csv") if p.exists()), None)
if not GEO:
    print("stations_geocoded.csv ni najden, kraji in popravki koordinat izpuščeni", file=sys.stderr)
for r in (read_csv(GEO) if GEO else []):
    m = re.search(r"(\d{4})\s+([^,]+)$", r.get("gurs_address") or "")
    if m:
        town[int(r["pk"])] = m.group(2).strip()
        zip_town.setdefault(m.group(1), m.group(2).strip())
        if r.get("gurs_lat") and r.get("gurs_lng") and r.get("method") == "address":
            gurs[int(r["pk"])] = (float(r["gurs_lat"]), float(r["gurs_lng"]), m.group(1))


def km(a, b):
    import math
    return math.hypot((a[0] - b[0]) * 111.2, (a[1] - b[1]) * 77.3)

# obdobja delovanja servisov
life = {int(r["pk"]): (r["first_seen"][:10] or "0000", r["last_seen"][:10] or "9999")
        for r in read_csv(SRC / "history/stations.csv")}

# dnevna zgodovina -> stanje na dan (forward fill)
events = defaultdict(list)
years = sorted(int(p.stem) for p in (SRC / "history/daily").glob("*.csv"))
for y in years:
    if y < int(TREND_FROM[:4]) - 1:
        continue
    for r in read_csv(SRC / f"history/daily/{y}.csv"):
        if r["fuel"] in ("95", "dizel"):
            events[r["date"]].append((int(r["station_pk"]), r["fuel"], float(r["price"]) if r["price"] else None))

state = {}
dates = sorted(events)
d = dt.date.fromisoformat(dates[0])
end = dt.date.fromisoformat(dates[-1])
if snap_ts:  # do dneva posnetka (lokalni čas), tudi če se 95/dizel zadnje dni nista spremenila
    snap_local = (dt.datetime.fromisoformat(snap_ts.replace("Z", "+00:00")) + dt.timedelta(hours=1)).date()
    end = max(end, snap_local)
trend = {k: [] for k in ("95", "95m", "dizel", "dizelm")}
day_prices = {}
mw_last = {}  # pk -> nad regulirano ceno na zadnji regulirani dan
names = {s["pk"]: s["name"] for s in search}
name_mw = lambda n: bool(re.search(r"\b(AC|HC)\b|AVTOCEST", (n or "").upper()))

while d <= end:
    ds = d.isoformat()
    for pk, fuel, p in events.get(ds, ()):
        state[(pk, fuel)] = p
    if MW_WINDOW[0] <= ds <= MW_WINDOW[1]:
        for fuel in ("95", "dizel"):
            vals = {pk: p for (pk, f), p in state.items() if f == fuel and ok(p)
                    and life.get(pk, ("0", "9"))[0] <= ds <= life.get(pk, ("0", "9"))[1]}
            if not vals:
                continue
            cap = Counter(round(v, 3) for v in vals.values()).most_common(1)[0][0]
            if fuel == "95":
                mw_last.clear()
            for pk, v in vals.items():
                if v > cap + 0.08:
                    mw_last[pk] = True
    day_prices[ds] = dict(state)
    d += dt.timedelta(days=1)


# Dokler so cene regulirane, odloča trenutni posnetek; po koncu regulacije zadnji regulirani dan.
cur_caps = {f: Counter(round(s["prices"][f], 3) for s in search if ok((s.get("prices") or {}).get(f))).most_common(1)[0][0]
            for f in ("95", "dizel")}
cur_above = {s["pk"] for s in search for f in ("95", "dizel")
             if ok((s.get("prices") or {}).get(f)) and s["prices"][f] > cur_caps[f] + 0.08}
regulated_now = bool(snap_ts) and snap_ts[:10] <= REF["date"]


def is_mw(pk, name):
    if name_mw(name):
        return True
    if regulated_now:
        return pk in cur_above
    return bool(mw_last.get(pk))


d = dt.date.fromisoformat(TREND_FROM)
while d <= end:
    ds = d.isoformat()
    st = day_prices.get(ds, {})
    for fuel in ("95", "dizel"):
        a, b = [], []
        for (pk, f), p in st.items():
            if f != fuel or not ok(p):
                continue
            lf = life.get(pk)
            if lf and not (lf[0] <= ds <= lf[1]):
                continue
            (b if is_mw(pk, names.get(pk, "")) else a).append(p)
        trend[fuel].append(round(statistics.fmean(a), 4) if a else None)
        trend[fuel + "m"].append(round(statistics.fmean(b), 4) if b else None)
    d += dt.timedelta(days=1)

# zadnja sprememba cene po servisu in gorivu (letošnje leto + lansko za začetek)
last = {}
for y in years[-2:]:
    p = SRC / f"history/prices/{y}.csv"
    if not p.exists():
        continue
    for r in read_csv(p):
        k = (int(r["station_pk"]), r["fuel"])
        price = float(r["price"]) if r["price"] else None
        prev = last.get(k)
        last[k] = (r["ts"], price, prev[1] if prev else None)

stations, errs, moved, stale = [], 0, 0, 0
# Regulirana goriva so se spreminjala tedensko; za ostala (avtoplin, 100 …) je mirovanje običajnejše.
_snap_day = dt.datetime.fromisoformat((snap_ts or "2026-01-01T00:00:00Z").replace("Z", "+00:00"))
stale_cut_for = lambda f: (_snap_day - dt.timedelta(days=60 if f in ("95", "dizel", "KOEL") else 180)).date().isoformat()
for s in search:
    lat, lng = s.get("lat"), s.get("lng")
    valid = bool(lat and lng and 45 <= lat <= 47 and 13 <= lng <= 17)
    g = gurs.get(s["pk"])
    # Objavljene koordinate, ki so več kot 2 km od uradnega naslova (GURS) z isto pošto, popravimo.
    if g and g[2] == str(s.get("zip_code") or "") and (not valid or km((lat, lng), g) > 2):
        lat, lng, valid = g[0], g[1], True
        moved += 1
    if not valid:
        continue
    pr, ch, old = {}, {}, {}
    for f, v in (s.get("prices") or {}).items():
        if v is None:
            continue
        if not ok(v):
            errs += 1
            continue
        lc = last.get((s["pk"], f))
        mp = mirror_now.get((s["pk"], f))
        fresh_change = live and ok(mp) and abs(mp - v) >= 0.0005
        # Cena, ki je servis predolgo ni posodobil, ne gre v primerjave (npr. dizel 1,186 € iz leta 2020).
        updated = snap_ts if fresh_change else (lc[0] if lc else life.get(s["pk"], ("0000",))[0])
        if updated[:10] < stale_cut_for(f):
            old[f] = [round(v, 3), updated[:10] if updated[:4] != "0000" else ""]
            stale += 1
            continue
        pr[f] = round(v, 3)
        if fresh_change:
            ch[f] = [snap_ts, round(mp, 3)]  # sprememba po zadnjem posnetku zrcala
        elif lc and ok(lc[2]) and abs((lc[1] or 0) - v) < 0.0005:
            ch[f] = [lc[0], round(lc[2], 3)]
    if not pr and not old:
        continue
    t = town.get(s["pk"]) or zip_town.get(str(s.get("zip_code") or ""), "")
    stations.append({
        "i": s["pk"], "n": nice(s["name"]), "a": nice(s.get("address") or ""), "t": t,
        "z": s.get("zip_code") or "", "la": round(lat, 5), "lo": round(lng, 5),
        "b": franch.get(s["franchise"], ""), "m": 1 if is_mw(s["pk"], s["name"]) else 0,
        "h": (s.get("open_hours") or "").strip(), "p": pr, "c": ch, **({"o": old} if old else {}),
    })

# zadnji dan trenda iz trenutnih cen
if live and trend["95"]:
    for fuel in ("95", "dizel"):
        a = [x["p"][fuel] for x in stations if fuel in x["p"] and not x["m"]]
        b = [x["p"][fuel] for x in stations if fuel in x["p"] and x["m"]]
        if a:
            trend[fuel][-1] = round(statistics.fmean(a), 4)
        if b:
            trend[fuel + "m"][-1] = round(statistics.fmean(b), 4)

OUT.mkdir(parents=True, exist_ok=True)
meta = {
    "v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "snap": snap_ts,
    "ref": ({"95": cur_caps["95"], "dizel": cur_caps["dizel"], "date": snap_ts[:10]} if regulated_now else REF),
    "refNow": regulated_now, "fuels": FUELS, "errors": errs, "moved": moved, "stale": stale, "live": live, "count": len(stations), "trend": {"from": TREND_FROM, **trend},
}
(OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
# en servis na vrstico, da so spremembe v gitu pregledne
lines = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in stations)
(OUT / "stations.json").write_text("[\n" + lines + "\n]\n", encoding="utf-8")
print(f"{len(stations)} servisov ({sum(x['m'] for x in stations)} AC/HC), {errs} neveljavnih cen, {moved} popravljenih lokacij, {stale} zastarelih cen, posnetek {snap_ts}, "
      f"trend {len(trend['95'])} dni, stations.json {(OUT / 'stations.json').stat().st_size // 1024} KB, "
      f"meta.json {(OUT / 'meta.json').stat().st_size // 1024} KB")
