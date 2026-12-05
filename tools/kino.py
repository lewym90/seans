#!/usr/bin/env python3
"""Seans – repertuar kin.

Zbiera seanse z kin, które udostępniają repertuar w formie możliwej do odczytania przez program,
łączy te same filmy z różnych kin i zapisuje jeden plik kino.json.

Obsługiwane: Cinema City (oficjalne dane z ich strony), Kino Bajka (dane osadzone na stronie repertuaru).
Multikino zabezpiecza dane przed odczytem automatycznym, więc w aplikacji jest tylko link do jego repertuaru.

Użycie:  python3 tools/kino.py OUT_DIR
"""
import html, json, os, re, sys, time, unicodedata, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Warsaw")
DAYS_AHEAD = 10
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36 Seans/1.0"
CC = "https://www.cinema-city.pl/pl/data-api-service/v1/quickbook/10103"

CINEMAS = [
    {"id": "cc1084", "city": "Lublin", "n": "Cinema City Plaza", "a": "ul. Lipowa 13", "src": "cc", "ext": "1084",
     "url": "https://www.cinema-city.pl/kina/plaza/1084"},
    {"id": "cc1094", "city": "Lublin", "n": "Cinema City Felicity", "a": "al. Witosa 32", "src": "cc", "ext": "1094",
     "url": "https://www.cinema-city.pl/kina/felicity/1094"},
    {"id": "bajka", "city": "Lublin", "n": "Kino Bajka", "a": "ul. Radziszewskiego 8", "src": "bajka",
     "url": "https://kinobajka.pl/repertuar/"},
    {"id": "multikino", "city": "Lublin", "n": "Multikino Lublin", "a": "al. Spółdzielczości Pracy 36", "src": "link",
     "url": "https://www.multikino.pl/repertuar/lublin"},
]

GENRES = {"action": "akcja", "adventure": "przygodowy", "animation": "animacja", "comedy": "komedia", "drama": "dramat",
          "horror": "horror", "thriller": "thriller", "crime": "kryminał", "family": "familijny", "fantasy": "fantasy",
          "sci-fi": "sci-fi", "romance": "romans", "documentary": "dokumentalny", "biography": "biograficzny",
          "music": "muzyczny", "musical": "musical", "war": "wojenny", "history": "historyczny", "western": "western",
          "mystery": "kryminał", "sport": "sportowy", "music-event": "koncert", "special-event": "wydarzenie"}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json,text/html;q=0.9"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")

def key(title):
    t = unicodedata.normalize("NFKD", title.lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"\b(2d|3d|imax|4dx|screenx|dubbing|napisy|pl|seans specjalny)\b", " ", t)
    return re.sub(r"[^a-z0-9]+", "", t)

films, shows, errors = {}, [], []

def film(title, **kw):
    k = key(title)
    f = films.setdefault(k, {"t": title})
    for a, b in kw.items():
        if b and not f.get(a): f[a] = b
    if kw.get("g"):
        f["g"] = sorted(set(f.get("g", [])) | set(kw["g"]))
    return k

def lang_of(attrs):
    if "dubbed" in attrs: return "dubbing"
    if "subbed" in attrs: return "napisy"
    if "original-lang-pl" in attrs: return "polski"
    if any(a.startswith("voiceover") for a in attrs): return "lektor"
    return ""

def fmt_of(attrs):
    out = [x.upper() for x in ("imax", "4dx", "screenx") if x in attrs]
    out.append("3D" if "3d" in attrs else "2D")
    return " ".join(out)

def age_of(attrs):
    for a in attrs:
        m = re.match(r"(\d+)-plus", a)
        if m: return int(m.group(1))
    return 0 if "bez-ograniczen" in attrs else None

def cinema_city(c, today, until):
    dates = json.loads(get(f"{CC}/dates/in-cinema/{c['ext']}/until/{until}?attr=&lang=pl_PL"))["body"]["dates"]
    for d in [x for x in dates if today <= x <= until]:
        body = json.loads(get(f"{CC}/film-events/in-cinema/{c['ext']}/at-date/{d}?attr=&lang=pl_PL"))["body"]
        fm = {}
        for f in body["films"]:
            at = f.get("attributeIds", [])
            g = [GENRES[a] for a in at if a in GENRES]
            fm[f["id"]] = film(f["name"], p=f.get("posterLink"), len=f.get("length"), y=int(f["releaseYear"]) if str(f.get("releaseYear", "")).isdigit() else None,
                               v=f.get("videoLink"), g=g, age=age_of(at), kids=1 if ("animation" in at and "family" in at) else 0,
                               ev=1 if "special-event" in at or "music-event" in at else 0)
        for e in body["events"]:
            if e["filmId"] not in fm: continue
            at = e.get("attributeIds", [])
            shows.append({"f": fm[e["filmId"]], "c": c["id"], "d": e["businessDay"], "h": e["eventDateTime"][11:16],
                          "v": fmt_of(at), "l": lang_of(at), "b": e.get("bookingLink") or c["url"],
                          **({"so": 1} if e.get("soldOut") else {}), **({"s": e["auditorium"]} if e.get("auditorium") else {})})
        time.sleep(0.4)

def bajka(c, today, until):
    s = get(c["url"])
    m = re.search(r"data-dane='([^']*)'", s)
    if not m: raise RuntimeError("brak danych repertuaru")
    data = json.loads(html.unescape(m.group(1)))
    buy = data.get("buy") or c["url"]
    halls = {"cz": "Sala czerwona", "nb": "Sala niebieska"}
    for d, items in data.get("dni", {}).items():
        if not (today <= d <= until): continue
        for it in items:
            meta = it.get("m", "")
            parts = [p.strip() for p in meta.split("·")]
            g = [x.strip() for x in parts[0].split(",")] if parts and "/" not in parts[0] and "min" not in parts[0] else []
            ver = next((p for p in parts if "/" in p), "")
            ln = next((int(x) for x in re.findall(r"(\d+)\s*min", meta)), None)
            lang = ver.split("/")[0].strip().lower() if ver else ""
            vfmt = ver.split("/")[1].strip().upper() if "/" in ver else "2D"
            age = int(it["w"]) if str(it.get("w", "")).isdigit() else None
            poster = re.sub(r"-\d+x\d+(\.\w+)$", r"\1", it.get("p") or "")
            k = film(html.unescape(it["t"]), p=poster, len=ln, g=g, age=age, kids=1 if it.get("dz") else 0, u=it.get("u"),
                     ev=1 if it.get("tag") else 0, tag=it.get("tag") or None)
            for sh in it.get("s", []):
                shows.append({"f": k, "c": c["id"], "d": d, "h": sh["g"], "v": vfmt or "2D", "l": lang, "b": buy,
                              "s": halls.get(sh.get("h"), "")})

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "tv"
    os.makedirs(out, exist_ok=True)
    now = datetime.now(TZ)
    today = now.strftime("%Y-%m-%d")
    until = (now + timedelta(days=DAYS_AHEAD)).strftime("%Y-%m-%d")
    for c in CINEMAS:
        try:
            if c["src"] == "cc": cinema_city(c, today, until)
            elif c["src"] == "bajka": bajka(c, today, until)
        except Exception as ex:
            errors.append(f"{c['n']}: {ex}")
            print("BŁĄD", c["n"], ex, file=sys.stderr)
    shows.sort(key=lambda s: (s["d"], s["h"], s["c"]))
    cnt = {}
    for s in shows: cnt[s["f"]] = cnt.get(s["f"], 0) + 1
    used = {k: v for k, v in films.items() if k in cnt}
    for k, v in used.items():
        v["n"] = cnt[k]
        if not v.get("g"): v.pop("g", None)
        for a in [a for a, b in v.items() if b in (None, "", 0) and a != "age"]: v.pop(a)
    res = {"generated": int(time.time()), "cinemas": [{k: c[k] for k in ("id", "city", "n", "a", "src", "url")} for c in CINEMAS],
           "films": used, "shows": shows, "errors": errors}
    with open(os.path.join(out, "kino.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, separators=(",", ":"))
    print("kino:", len(used), "filmów,", len(shows), "seansów", ("| błędy: " + "; ".join(errors)) if errors else "")

if __name__ == "__main__":
    main()
