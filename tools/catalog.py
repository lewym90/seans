#!/usr/bin/env python3
"""Seans – wykrywanie nowości w serwisach VOD.

Co kilka godzin spisuje pełny polski katalog popularnych serwisów (dane TMDB / JustWatch),
porównuje go z poprzednim spisem i zapisuje, co doszło, a co zniknęło.

Pliki wynikowe (w OUT_DIR):
  catalog_state.json  – aktualny spis (potrzebny do następnego porównania)
  nowosci.json        – zdarzenia z ostatnich 30 dni: dodane / usunięte tytuły

Wymaga zmiennej TMDB_TOKEN (token v4 albo klucz v3).
Użycie:  python3 tools/catalog.py OUT_DIR
"""
import json, os, re, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = os.environ.get("TMDB_API", "https://api.themoviedb.org/3")
PREV = os.environ.get("PREV_URL", "https://raw.githubusercontent.com/lewym90/seans/tv-data/")
TOKEN = os.environ.get("TMDB_TOKEN", "").strip()
if not TOKEN:
    _kf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tmdb.key")
    if os.path.exists(_kf): TOKEN = open(_kf).read().strip()
REGION = "PL"
KEEP_DAYS = 30
POPULAR = re.compile(r"^(netflix|amazon prime video|disney plus|disney\+|max|hbo max|apple tv\+?|apple tv plus|skyshowtime|"
                     r"canal\+.*|player|polsat box go|cda premium|viaplay|tvp vod|mubi|crunchyroll|filmbox\+?|pluto tv)$", re.I)

def call(path, params=None, tries=5):
    params = dict(params or {})
    headers = {"accept": "application/json", "User-Agent": "Seans/1.0 (+https://github.com/lewym90/seans)"}
    if len(TOKEN) > 40: headers["Authorization"] = "Bearer " + TOKEN
    else: params["api_key"] = TOKEN
    url = API + path + "?" + urllib.parse.urlencode(params)
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500: time.sleep(1.5 * (i + 1)); continue
            raise
        except Exception:
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("TMDB nie odpowiada: " + path)

def get_prev(name):
    try:
        with urllib.request.urlopen(PREV + name + "?t=" + str(int(time.time())), timeout=60) as r:
            return json.loads(r.read())
    except Exception:
        return None

def providers():
    out = {}
    for t in ("movie", "tv"):
        for p in call(f"/watch/providers/{t}", {"watch_region": REGION, "language": "pl-PL"}).get("results", []):
            if POPULAR.match(p["provider_name"].strip()): out[p["provider_id"]] = p["provider_name"]
    return out

def scan(pid, typ):
    """Zwraca {klucz: metadane} dla jednego serwisu i typu (film/serial)."""
    base = {"watch_region": REGION, "with_watch_providers": pid, "with_watch_monetization_types": "flatrate|free|ads",
            "language": "pl-PL", "sort_by": "popularity.desc", "include_adult": "false"}
    first = call(f"/discover/{typ}", {**base, "page": 1})
    pages = min(first.get("total_pages", 1), 500)
    res = [first] + list(ThreadPoolExecutor(6).map(lambda n: call(f"/discover/{typ}", {**base, "page": n}), range(2, pages + 1)))
    items = {}
    for d in res:
        for x in d.get("results", []):
            k = ("m" if typ == "movie" else "t") + str(x["id"])
            items[k] = {"n": x.get("title") or x.get("name") or "", "p": x.get("poster_path") or "", "b": x.get("backdrop_path") or "",
                        "v": round(x.get("vote_average") or 0, 1), "vc": x.get("vote_count") or 0, "pop": round(x.get("popularity") or 0, 1),
                        "y": (x.get("release_date") or x.get("first_air_date") or "")[:4]}
    return items, first.get("total_results", len(items))

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "out"
    os.makedirs(out, exist_ok=True)
    if not TOKEN:
        print("Brak TMDB_TOKEN – pomijam nowości.", file=sys.stderr); return
    now = int(time.time())
    prev = get_prev("catalog_state.json") or {}
    prev_items = prev.get("seen", {})           # klucz -> {id serwisu: kiedy ostatnio widziany}
    prev_cnt = prev.get("cnt", {})              # "pid:typ" -> liczba
    prev_events = (get_prev("nowosci.json") or {}).get("events", [])
    provs = providers()
    print("Serwisy:", ", ".join(f"{v} ({k})" for k, v in provs.items()))

    cur_items, meta, cnt, unreliable = {}, {}, {}, set()
    for pid in provs:
        for typ in ("movie", "tv"):
            key = f"{pid}:{typ}"
            try:
                items, total = scan(pid, typ)
            except Exception as ex:
                print("Błąd skanu", provs[pid], typ, ex, file=sys.stderr)
                unreliable.add(key); continue
            cnt[key] = len(items)
            old = prev_cnt.get(key, 0)
            # gwałtowny spadek = najpewniej problem po stronie danych, a nie prawdziwe zmiany
            if old and len(items) < old * 0.8:
                print(f"Podejrzany spadek {provs[pid]} {typ}: {old} -> {len(items)}", file=sys.stderr)
                unreliable.add(key)
            for k, m in items.items():
                cur_items.setdefault(k, set()).add(pid)
                meta[k] = m
    # dla niepewnych skanów zachowaj poprzedni stan danego serwisu
    for key in unreliable:
        pid, typ = key.split(":"); pid = int(pid); pref = "m" if typ == "movie" else "t"
        cnt[key] = prev_cnt.get(key, 0)
        for k, ps in prev_items.items():
            if k.startswith(pref) and str(pid) in ps: cur_items.setdefault(k, set()).add(pid)

    # pamięć „ostatnio widziany”: tytuł, który na jeden spis wypadł (np. przesunięcie stron), nie wraca jako nowość,
    # a usunięcie zgłaszamy dopiero, gdy tytułu nie ma od ponad doby
    GONE = 24 * 3600
    seen = {k: dict(v) for k, v in prev_items.items()}
    old_meta = prev.get("meta", {})
    events = []
    for k, ps in cur_items.items():
        before = sorted(int(x) for x in seen.get(k, {}))
        added = sorted(pid for pid in ps if str(pid) not in seen.get(k, {}))
        if added and prev_items and k in meta:
            events.append({"k": k, "t": now, "a": added, **({"o": before} if before else {}), **meta[k]})
        for pid in ps: seen.setdefault(k, {})[str(pid)] = now
    for k in list(seen):
        gone = sorted(int(pid) for pid, ts in seen[k].items() if now - ts > GONE)
        if gone:
            events.append({"k": k, "t": now, "r": gone, **(meta.get(k) or old_meta.get(k) or {})})
            for pid in gone: del seen[k][str(pid)]
        if not seen[k]: del seen[k]
    cutoff = now - KEEP_DAYS * 86400
    all_events = [e for e in prev_events if e.get("t", 0) >= cutoff] + events
    baseline = (get_prev("nowosci.json") or {}).get("baseline") or now

    with open(os.path.join(out, "catalog_state.json"), "w", encoding="utf-8") as fh:
        json.dump({"t": now, "seen": seen, "cnt": cnt, "meta": {k: {"n": m["n"], "p": m["p"], "y": m["y"]} for k, m in meta.items()}}, fh, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(out, "nowosci.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated": now, "baseline": baseline, "providers": {str(k): v for k, v in provs.items()}, "events": all_events},
                  fh, ensure_ascii=False, separators=(",", ":"))
    print(f"Katalog: {len(seen)} tytułów; nowe zdarzenia: +{sum(1 for e in events if 'a' in e)} / -{sum(1 for e in events if 'r' in e)}"
          + (" (pierwszy spis – punkt odniesienia)" if not prev_items else ""))

def keep_previous(out):
    """Gdy skan się nie udał, przepisz poprzednie pliki, żeby nie stracić historii nowości."""
    for name in ("catalog_state.json", "nowosci.json"):
        d = get_prev(name)
        if d is not None:
            with open(os.path.join(out, name), "w", encoding="utf-8") as fh:
                json.dump(d, fh, ensure_ascii=False, separators=(",", ":"))

if __name__ == "__main__":
    out_dir = sys.argv[1] if len(sys.argv) > 1 else "out"
    try:
        main()
    except Exception as ex:
        print("Skan nieudany, zostawiam poprzednie dane:", ex, file=sys.stderr)
        os.makedirs(out_dir, exist_ok=True)
        keep_previous(out_dir)
        sys.exit(1)
    if not TOKEN:
        os.makedirs(out_dir, exist_ok=True)
        keep_previous(out_dir)
