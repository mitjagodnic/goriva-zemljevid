#!/usr/bin/env python3
"""Prenese trenutne cene z vseh servisov z uradnega API-ja goriva.si.

Uporaba:  python3 fetch.py <izhodna_datoteka.json>
"""
import datetime as dt
import json
import sys
import time
import urllib.request

OUT = sys.argv[1] if len(sys.argv) > 1 else "live.json"
url = "https://goriva.si/api/v1/search/?format=json"
results, pages = [], 0
while url and pages < 100:
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kje-natociti/1.0 (zemljevid cen goriv)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                page = json.load(r)
            break
        except Exception as e:  # ponovi ob začasni napaki
            if attempt == 2:
                raise
            print(f"Ponovni poskus ({e})", file=sys.stderr)
            time.sleep(5)
    results += page["results"]
    url = page.get("next")
    pages += 1

if len(results) < 300:
    sys.exit(f"Premalo servisov ({len(results)}), podatki niso shranjeni.")
ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
with open(OUT, "w", encoding="utf-8") as f:
    json.dump({"ts": ts, "results": results}, f, ensure_ascii=False)
print(f"{len(results)} servisov z goriva.si ({pages} strani), {ts}")
