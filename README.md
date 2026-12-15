# Kje natočiti najceneje

Zemljevid cen goriv na vseh bencinskih servisih v Sloveniji, z barvo glede na zadnjo regulirano ceno
(bencin 95: 1,523 €, dizel: 1,669 €, veljala do 15. 12. 2026).

## Kako deluje

- `index.html` – celotna aplikacija, narejena najprej za telefon: zemljevid čez cel zaslon, polica najcenejših, seznam.
- `leaflet.js`, `leaflet.css` – knjižnica za zemljevid (Leaflet 1.9.4, BSD-2), priložena, da stran ni odvisna od zunanjega strežnika.
- `stations.json`, `meta.json` – cene po servisih in zgodovina povprečij; ustvari jih `build.py`.
- `geo.json` – meje Slovenije in sosed (Natural Earth), rezervna podlaga, če se podlaga z ulicami ne naloži.
- Podlaga z ulicami: © sodelavci OpenStreetMap (siva, v temni temi obrnjena), naložena neposredno v brskalniku.
- `fetch.py` – prenese trenutne cene z uradnega API-ja [goriva.si](https://goriva.si).
- `.github/workflows/osvezi.yml` – vsako uro zažene `fetch.py`, zgodovino doda iz odprtega zrcala
  [stefanb/goriva-data](https://github.com/stefanb/goriva-data), zgradi podatke, shrani nove cene in objavi stran
  na GitHub Pages. Odprta stran sama ponovno naloži podatke vsakih 10 minut.

## Objava

Stran se objavi samodejno prek GitHub Actions (Settings → Pages → Source: *GitHub Actions*).
Ročni zagon: zavihek Actions → »Osveži cene goriv« → Run workflow.

Lokalni preizkus: `python3 -m http.server` v tej mapi in odpri http://localhost:8000.

## Sveže slike za deljenje in medije

Ob vsaki osvežitvi se na novo izrišejo tri slike s trenutnimi cenami:

- [og.png](https://mitjagodnic.github.io/goriva-zemljevid/og.png): predogled, ki ga pokažejo Viber, WhatsApp, Facebook in drugi, ko nekdo deli povezavo
- [danes.png](https://mitjagodnic.github.io/goriva-zemljevid/danes.png): pokončna grafika za bencin 95 (najceneje, povprečje zunaj avtocest, najdražje)
- [danes-dizel.png](https://mitjagodnic.github.io/goriva-zemljevid/danes-dizel.png): enaka grafika za dizel

Uredništva jih lahko prosto uporabijo z navedbo vira. Slike izriše `og.py` (Pillow) s pisavo Archivo (SIL Open Font License).
