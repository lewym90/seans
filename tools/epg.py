#!/usr/bin/env python3
"""Seans – przygotowanie programu TV.

Pobiera polski program telewizyjny (XMLTV) z epg.ovh, zostawia popularne polskie kanały,
przypisuje każdą pozycję do kategorii (film, serial, sport, ...), wykrywa powtórki
i zapisuje lekkie pliki JSON – jeden na każdy dzień telewizyjny (05:00–05:00).

Użycie:  python3 tools/epg.py OUT_DIR [plik.xml|plik.gz]
"""
import gzip, io, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

SRC = "https://epg.ovh/pl.gz"
TZ = ZoneInfo("Europe/Warsaw")
DAY_START_HOUR = 5

# (id w epg.ovh, nazwa wyświetlana, grupa)
CHANNELS = [
 # ogólne
 ("TVP 1","TVP 1","Ogólne"),("TVP 2","TVP 2","Ogólne"),("Polsat","Polsat","Ogólne"),("TVN","TVN","Ogólne"),
 ("TV 4","TV4","Ogólne"),("TV Puls","TV Puls","Ogólne"),("TVN 7","TVN 7","Ogólne"),("TV 6","TV6","Ogólne"),
 ("Puls 2","Puls 2","Ogólne"),("Super Polsat","Super Polsat","Ogólne"),("TTV","TTV","Ogólne"),("Fokus TV","Fokus TV","Ogólne"),
 ("METRO","Metro","Ogólne"),("NOWA TV","Nowa TV","Ogólne"),("ZOOM TV","Zoom TV","Ogólne"),("WP","WP","Ogólne"),
 ("Tele 5","Tele 5","Ogólne"),("Polsat 2","Polsat 2","Ogólne"),("TVP 3","TVP 3","Ogólne"),("TVP Polonia","TVP Polonia","Ogólne"),
 ("Kanal Zero TV","Kanał Zero","Ogólne"),("Antena","Antena","Ogólne"),("13TV HD","13 TV","Ogólne"),
 ("TVP HD","TVP HD","Ogólne"),("TVP Seriale","TVP Seriale","Ogólne"),("TVP Rozrywka","TVP Rozrywka","Ogólne"),
 ("TVP Kultura","TVP Kultura","Ogólne"),("TVP Historia","TVP Historia","Ogólne"),("TVP Dokument","TVP Dokument","Ogólne"),
 ("TVP Nauka","TVP Nauka","Ogólne"),("TVP Kobieta","TVP Kobieta","Ogólne"),("Polsat Rodzina","Polsat Rodzina","Ogólne"),
 ("Polsat Café","Polsat Café","Ogólne"),("Polsat Play","Polsat Play","Ogólne"),("Polsat 1","Polsat 1","Ogólne"),
 ("TVN Style","TVN Style","Ogólne"),("TVN Turbo","TVN Turbo","Ogólne"),("Polsat Reality","Polsat Reality","Ogólne"),
 ("Kabaret TV","Kabaret TV","Ogólne"),
 # filmowe i serialowe
 ("TVN Fabuła","TVN Fabuła","Filmy i seriale"),("Stopklatka TV","Stopklatka","Filmy i seriale"),("Kino Polska","Kino Polska","Filmy i seriale"),
 ("Polsat Film","Polsat Film","Filmy i seriale"),("Polsat Film 2","Polsat Film 2","Filmy i seriale"),("Ale Kino+","Ale kino+","Filmy i seriale"),
 ("Canal+ Premium","Canal+ Premium","Filmy i seriale"),("Canal+ 1","Canal+ 1","Filmy i seriale"),("Canal+ Film","Canal+ Film","Filmy i seriale"),
 ("Canal+ Seriale","Canal+ Seriale","Filmy i seriale"),("Canal+ Family","Canal+ Family","Filmy i seriale"),
 ("HBO","HBO","Filmy i seriale"),("HBO 2","HBO 2","Filmy i seriale"),("HBO 3","HBO 3","Filmy i seriale"),
 ("Cinemax","Cinemax","Filmy i seriale"),("Cinemax 2","Cinemax 2","Filmy i seriale"),("AMC","AMC","Filmy i seriale"),
 ("Paramount Channel","Paramount Channel","Filmy i seriale"),("Warner TV","Warner TV","Filmy i seriale"),("FX","FX","Filmy i seriale"),
 ("FX Comedy","FX Comedy","Filmy i seriale"),("Comedy Central","Comedy Central","Filmy i seriale"),
 ("Polsat Comedy Central Extra","Polsat Comedy Central Extra","Filmy i seriale"),("SCI FI","SciFi","Filmy i seriale"),
 ("13 Ulica","13 Ulica","Filmy i seriale"),("AXN","AXN","Filmy i seriale"),("AXN Black","AXN Black","Filmy i seriale"),
 ("AXN Spin","AXN Spin","Filmy i seriale"),("AXN White","AXN White","Filmy i seriale"),("CBS Europa","CBS Europa","Filmy i seriale"),
 ("CBS Action","CBS Action","Filmy i seriale"),("Skyshowtime 1","SkyShowtime 1","Filmy i seriale"),("Skyshowtime 2","SkyShowtime 2","Filmy i seriale"),
 ("FILMBOX+ One","FilmBox+ One","Filmy i seriale"),("FILMBOX+ Hits","FilmBox+ Hits","Filmy i seriale"),("FILMBOX+ Action","FilmBox+ Action","Filmy i seriale"),
 ("FILMBOX+ Festival","FilmBox+ Festival","Filmy i seriale"),("FILMBOX+ Emotion","FilmBox+ Emotion","Filmy i seriale"),
 ("FILMBOX+ Comedy","FilmBox+ Comedy","Filmy i seriale"),("Filmbox Family","FilmBox Family","Filmy i seriale"),("Kino TV","Kino TV","Filmy i seriale"),
 ("FILMAX","Filmax","Filmy i seriale"),("Epic Drama","Epic Drama","Filmy i seriale"),("ROMANCE TV","Romance TV","Filmy i seriale"),
 ("Polsat Seriale","Polsat Seriale","Filmy i seriale"),("POLSAT ROMANS","Polsat Romans","Filmy i seriale"),("NOVELA TV","Novela TV","Filmy i seriale"),
 ("BBC First","BBC First","Filmy i seriale"),("BBC Brit","BBC Brit","Filmy i seriale"),("Sundance TV","Sundance TV","Filmy i seriale"),
 ("Lifetime","Lifetime","Filmy i seriale"),("TVP Kryminaly","TVP Kryminały","Filmy i seriale"),
 # dokument i lifestyle
 ("Discovery Channel","Discovery Channel","Dokument i lifestyle"),("Discovery Science","Discovery Science","Dokument i lifestyle"),
 ("Discovery Historia","Discovery Historia","Dokument i lifestyle"),("Discovery Life","Discovery Life","Dokument i lifestyle"),
 ("DTX","DTX","Dokument i lifestyle"),("ID","ID","Dokument i lifestyle"),("TLC","TLC","Dokument i lifestyle"),("HGTV","HGTV","Dokument i lifestyle"),
 ("Food Network","Food Network","Dokument i lifestyle"),("Travel Channel","Travel Channel","Dokument i lifestyle"),
 ("National Geographic Channel","National Geographic","Dokument i lifestyle"),("National Geographic Wild","Nat Geo Wild","Dokument i lifestyle"),
 ("Nat Geo People","Nat Geo People","Dokument i lifestyle"),("Animal Planet","Animal Planet","Dokument i lifestyle"),
 ("HISTORY","History","Dokument i lifestyle"),("History 2","History 2","Dokument i lifestyle"),("Planete+","Planete+","Dokument i lifestyle"),
 ("Canal+ Dokument","Canal+ Dokument","Dokument i lifestyle"),("Canal+ Kuchnia","Canal+ Kuchnia","Dokument i lifestyle"),
 ("Canal+ Domo","Canal+ Domo","Dokument i lifestyle"),("DOCUBOX","Docubox","Dokument i lifestyle"),("Polsat Doku","Polsat Doku","Dokument i lifestyle"),
 ("Polsat Viasat History","Polsat Viasat History","Dokument i lifestyle"),("Polsat Viasat Nature","Polsat Viasat Nature","Dokument i lifestyle"),
 ("POLSAT Viasat Explore","Polsat Viasat Explore","Dokument i lifestyle"),("Viasat True Crime","Viasat True Crime","Dokument i lifestyle"),
 ("CI Polsat","CI Polsat","Dokument i lifestyle"),("BBC Earth","BBC Earth","Dokument i lifestyle"),("BBC Lifestyle","BBC Lifestyle","Dokument i lifestyle"),
 ("E! Entertainment","E!","Dokument i lifestyle"),("Motowizja","Motowizja","Dokument i lifestyle"),
 # sport
 ("TVP Sport","TVP Sport","Sport"),("Polsat Sport 1","Polsat Sport 1","Sport"),("Polsat Sport 2","Polsat Sport 2","Sport"),
 ("Polsat Sport 3","Polsat Sport 3","Sport"),("Polsat Sport Extra","Polsat Sport Extra","Sport"),("Polsat Sport Fight","Polsat Sport Fight","Sport"),
 ("Polsat Sport Premium 1","Polsat Sport Premium 1","Sport"),("Polsat Sport Premium 2","Polsat Sport Premium 2","Sport"),
 ("Eleven Sports 1","Eleven Sports 1","Sport"),("Eleven Sports 2","Eleven Sports 2","Sport"),("Eleven Sports 3","Eleven Sports 3","Sport"),
 ("Eleven Sports 4","Eleven Sports 4","Sport"),("Canal+ Sport","Canal+ Sport","Sport"),("Canal+ Sport 2","Canal+ Sport 2","Sport"),
 ("Canal+ Sport 3","Canal+ Sport 3","Sport"),("Canal+ Sport 4","Canal+ Sport 4","Sport"),("Canal+ Sport 5","Canal+ Sport 5","Sport"),
 ("Eurosport","Eurosport 1","Sport"),("Eurosport 2","Eurosport 2","Sport"),("Sportklub","Sportklub","Sport"),
 ("Extreme Sports Channel","Extreme Sports","Sport"),("FightBox","FightBox","Sport"),
 # dzieci
 ("TVP ABC","TVP ABC","Dzieci"),("TVP ABC 2","TVP ABC 2","Dzieci"),("Cartoon Network","Cartoon Network","Dzieci"),("CARTOONITO","Cartoonito","Dzieci"),
 ("Nickelodeon","Nickelodeon","Dzieci"),("Nick Jr.","Nick Jr.","Dzieci"),("Disney Channel","Disney Channel","Dzieci"),("Disney Junior","Disney Junior","Dzieci"),
 ("Disney XD","Disney XD","Dzieci"),("Teletoon","Teletoon+","Dzieci"),("Minimini+","MiniMini+","Dzieci"),("Polsat JimJam","Polsat JimJam","Dzieci"),
 ("TOP KIDS","Top Kids","Dzieci"),("BBC CBeebies","CBeebies","Dzieci"),
 # informacje
 ("TVP Info","TVP Info","Informacje"),("TVN 24","TVN24","Informacje"),("TVN 24 BiS","TVN24 BiS","Informacje"),("Polsat News","Polsat News","Informacje"),
 ("Polsat News Polityka","Polsat News Polityka","Informacje"),("Republika","Republika","Informacje"),("wPolsce 24","wPolsce24","Informacje"),
 ("Wydarzenia 24","Wydarzenia 24","Informacje"),("Euronews Polska","Euronews","Informacje"),("TVP World","TVP World","Informacje"),
 ("Biznes 24","Biznes24","Informacje"),("CNN","CNN","Informacje"),("BBC World News","BBC News","Informacje"),
 # muzyka
 ("Polsat Music","Polsat Music","Muzyka"),("Eska TV","Eska TV","Muzyka"),("Polo TV","Polo TV","Muzyka"),("Vox Music TV","Vox Music TV","Muzyka"),
 ("MTV Polska","MTV Polska","Muzyka"),("Kino Polska Muzyka","Kino Polska Muzyka","Muzyka"),("4FUN TV","4FUN TV","Muzyka"),
]
CH_INDEX = {cid: i for i, (cid, _, _) in enumerate(CHANNELS)}
GROUP_OF = {cid: g for cid, _, g in CHANNELS}

# ---------- kategorie ----------
def norm(s): return (s or "").strip().lower()

FILM_GENRES = [
 ("akcja", ["sensac", "akcji", "akcja", "action"]),
 ("komedia", ["komedi", "comedy"]),
 ("thriller", ["thriller", "kryminał", "kryminal", "crime", "gangster"]),
 ("horror", ["horror", "groza"]),
 ("scifi", ["sci-fi", "sf", "science fiction", "fantasy", "fantastyczn"]),
 ("przygoda", ["przygod", "adventure"]),
 ("animacja", ["animowan", "animacja", "animation"]),
 ("romans", ["romans", "romantyczn", "melodramat", "romance"]),
 ("wojenny", ["wojenn", "war"]),
 ("western", ["western"]),
 ("biografia", ["biograf", "historyczn"]),
 ("dramat", ["dramat", "obyczaj", "drama", "psychologiczn"]),
 ("familijny", ["familijn", "family"]),
]
SPORT_WORDS = ["sport", "football", "piłk", "pilk", "siatk", "koszyk", "basket", "hokej", "hockey", "tenis", "tennis",
               "żużel", "zuzel", "speedway", "boks", "boxing", "mma", "ksw", "ufc", "formuła", "formula", "f1", "motogp",
               "skoki narciarskie", "biathlon", "narciar", "kolarst", "lekkoatlet", "pływ", "golf", "rugby", "snooker",
               "darts", "rzutki", "liga", "mecz", "mundial", "mistrzostw", "puchar"]

def classify(cats, title, channel, minutes):
    c = " | ".join(norm(x) for x in cats)
    t = norm(title)
    grp = GROUP_OF.get(channel, "")
    if "erotycz" in c: return None
    if "kodi w pigulce" in c or t.startswith("brak źródła"): return None
    if grp == "Sport" or any(w in c for w in ["sport", "football", "hockey", "basketball", "motorsport", "piłka", "tennis", "boxing"]):
        return "sport"
    if t in ("zakończenie programu", "koniec programu", "przerwa w programie"): return None
    if "serial" in c or "telenowel" in c or c in ("drama", "comedy", "crime", "sitcom"):
        if "dokument" in c and "fabularno" not in c and "paradokument" not in c: return "dok"
        if ("animowany" in c and "dorosłych" not in c) or "dla dzieci" in c or "anime" in c: return "dzieci"
        if "paradokument" in c: return "rozr"
        return "serial"
    if "film" in c or re.search(r"\b(komedia|thriller|horror|dramat|western|melodramat|komediodramat)\b", c):
        if "dokument" in c: return "dok"
        if "magazyn filmowy" in c: return "rozr"
        if ("animowany" in c or "dla dzieci" in c) and minutes < 70: return "dzieci"
        if minutes < 50: return "inne"
        return "film"
    if any(w in c for w in ["dokument", "przyrodnicz", "reportaż", "popularnonauk", "historyczny", "cykl reportaży"]): return "dok"
    if any(w in c for w in ["dla dzieci", "animowan", "bajka", "dla młodzieży"]) or grp == "Dzieci": return "dzieci"
    if any(w in c for w in ["informac", "publicyst", "wiadomości", "pogoda", "news", "ekonomiczny", "polityczny"]) or grp == "Informacje": return "info"
    if any(w in c for w in ["muzycz", "koncert", "teledysk", "music", "muzyka"]) or grp == "Muzyka": return "muz"
    if any(w in c for w in ["rozryw", "reality", "teleturniej", "talk", "show", "kabaret", "kulinarn", "magazyn", "lifestyle", "poradnik"]): return "rozr"
    if any(w in t for w in SPORT_WORDS[:22]): return "sport"
    return "inne"

def film_genre(cats):
    c = " | ".join(norm(x) for x in cats)
    for key, words in FILM_GENRES:
        if any(w in c for w in words): return key
    return ""

SPORT_DISC = [
 ("Piłka nożna", ["liga włoska", "liga francuska", "liga niemiecka", "liga portugalska", "liga hiszpańska", "liga angielska", "puchar niemiec", "puchar anglii", "puchar włoch", "calcio", "turbokozak", "piłka nożna", "pilka nozna", "football", "ekstraklasa", "liga mistrzów", "premier league", "laliga", "la liga", "serie a", "bundesliga", "ligue 1", "liga europy", "liga konferencji", "1 liga", "puchar polski", "mundial", "mistrzostwa świata w piłce"]),
 ("Siatkówka", ["siatk"]),
 ("Skoki narciarskie", ["skoki narciarskie", "skoków narciarskich"]),
 ("Sporty zimowe", ["skeleton", "kombinacja norweska", "biathlon", "biegi narciarskie", "narciarstwo", "łyżwiar", "short track", "bobsle", "saneczk", "snowboard"]),
 ("Piłka ręczna", ["piłka ręczna", "pilka reczna", "handball"]),
 ("Koszykówka", ["koszyk", "basketball", "nba", "euroliga"]),
 ("Hokej", ["hokej", "hockey", "nhl"]),
 ("Tenis", ["tenis", "tennis", "atp", "wta"]),
 ("Żużel", ["żużel", "zuzel", "speedway"]),
 ("Sporty walki", ["sporty walki", "wwe", "aew", "wrestling", "kpw", "boks", "boxing", "mma", "ksw", "ufc", "kickbox", "fame", "gala"]),
 ("Motorsport", ["endurance", "racing", "rsmp", "formuła", "formula", "f1", "motogp", "rajd", "wrc", "nascar", "indycar", "motocykl", "dakar"]),
 ("Kolarstwo", ["kolarst", "tour de", "giro", "vuelta"]),
 ("Lekkoatletyka", ["lekkoatlet", "maraton"]),
 ("Snooker i darts", ["snooker", "darts", "rzutki"]),
 ("Golf", ["golf"]),
 ("Futbol amerykański", ["nfl", "futbol amerykański", "american football"]),
]
def sport_disc(title, cats):
    t = norm(title) + " | " + " | ".join(norm(x) for x in cats)
    for name, words in SPORT_DISC:
        if any(w in t for w in words): return name
    return "Inne"

def is_match(title):
    t = norm(title)
    return bool(re.search(r"\bmecz\b|\s[-–]\s.+\s[-–]\s|\bvs\.?\b|:\s*[A-ZŁŚŻ].+\s[-–]\s[A-ZŁŚŻ]", title)) or " mecz" in t or "gala" in t

# ---------- parsowanie ----------
def parse_time(s):
    return datetime.strptime(s[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone(timedelta(hours=int(s[16:18]) * (1 if s[15] == "+" else -1), minutes=int(s[18:20])))) if len(s) >= 20 else datetime.strptime(s[:14], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)

def tv_day(dt):
    local = dt.astimezone(TZ)
    if local.hour < DAY_START_HOUR: local -= timedelta(days=1)
    return local.strftime("%Y-%m-%d")

def clean(s, n=None):
    s = re.sub(r"\s+", " ", (s or "").strip())
    if n and len(s) > n:
        s = s[:n].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return s

def https(u):
    if not u: return ""
    return "https://" + u[7:] if u.startswith("http://") else u

def load(src):
    if src.startswith("http"):
        req = urllib.request.Request(src, headers={"User-Agent": "Seans-TV/1.0 (+https://github.com/lewym90/seans)"})
        with urllib.request.urlopen(req, timeout=180) as r: data = r.read()
    else:
        data = open(src, "rb").read()
    if data[:2] == b"\x1f\x8b": data = gzip.decompress(data)
    return data

def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "tv"
    src = sys.argv[2] if len(sys.argv) > 2 else SRC
    data = load(src)
    os.makedirs(out, exist_ok=True)
    logos = {}
    progs = []
    for ev, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag == "channel":
            cid = el.get("id")
            if cid in CH_INDEX:
                ic = el.find("icon")
                logos[cid] = https(ic.get("src")) if ic is not None else ""
            el.clear()
        elif el.tag == "programme":
            cid = el.get("channel")
            if cid in CH_INDEX:
                try:
                    st, en = parse_time(el.get("start")), parse_time(el.get("stop"))
                except Exception:
                    el.clear(); continue
                title = clean(el.findtext("title"))
                cats = [x.text or "" for x in el.findall("category")]
                mins = int((en - st).total_seconds() // 60)
                kind = classify(cats, title, cid, mins)
                if kind and title and mins > 0:
                    cr = el.find("credits")
                    directors = [clean(d.text) for d in (cr.findall("director") if cr is not None else [])][:2]
                    actors = []
                    for a in (cr.findall("actor") if cr is not None else [])[:5]:
                        n = clean(a.text)
                        if " - " in n: n = n.split(" - ", 1)[1]
                        actors.append(n)
                    star = el.findtext("star-rating/value") or ""
                    m = re.match(r"(\d+(?:\.\d+)?)/10", star)
                    ic = el.find("icon")
                    ep = clean(el.findtext("episode-num"))
                    genre = clean(next((c for c in cats if c and norm(c) not in ("sport", "sports")), cats[0] if cats else ""))
                    p = {"c": CH_INDEX[cid], "s": int(st.timestamp()), "e": int(en.timestamp()), "t": title, "k": kind}
                    sub = clean(el.findtext("sub-title"))
                    if sub and sub != title: p["st"] = sub
                    if genre: p["g"] = genre
                    y = clean(el.findtext("date"))[:4]
                    if y.isdigit(): p["y"] = int(y)
                    co = clean(el.findtext("country"))
                    if '"' in co: co = ", ".join(x.strip() for x in re.findall(r'"([^"]+)"', co))
                    if co: p["co"] = co
                    rich = kind in ("film", "serial", "sport", "dok", "rozr")
                    d = clean(el.findtext("desc"), 320 if kind == "film" else 220) if rich else ""
                    if d: p["d"] = d
                    if directors and kind in ("film", "serial"): p["dr"] = ", ".join(directors)
                    if actors and kind in ("film", "serial"): p["a"] = ", ".join(actors[:4])
                    if m: p["r"] = float(m.group(1))
                    age = clean(el.findtext("rating/value")).rstrip("+")
                    if age.isdigit() and age != "0": p["age"] = int(age)
                    if ep: p["ep"] = ep
                    if rich and ic is not None and ic.get("src"): p["i"] = https(ic.get("src"))
                    if kind == "film": p["fg"] = film_genre(cats)
                    if kind == "sport":
                        p["sd"] = sport_disc(title, cats)
                        if is_match(title): p["m"] = 1
                    progs.append(p)
            el.clear()
    # powtórki: ten sam tytuł (i odcinek) emitowany wcześniej w tym samym tygodniu
    progs.sort(key=lambda p: (p["s"], p["c"]))
    first = {}
    for p in progs:
        if p["k"] in ("info", "muz"): continue
        key = (norm(p["t"]), p.get("ep", ""), p.get("st", "") if p["k"] != "film" else "")
        if key in first and first[key] < p["s"]:
            p["rp"] = 1
        else:
            first.setdefault(key, p["s"])
    days = {}
    for p in progs:
        days.setdefault(tv_day(datetime.fromtimestamp(p["s"], timezone.utc)), []).append(p)
    today = tv_day(datetime.now(timezone.utc))
    keep = sorted(d for d in days if d >= (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d"))
    for f in os.listdir(out):
        if re.match(r"\d{4}-\d{2}-\d{2}\.json$", f) and f[:-5] not in keep:
            os.remove(os.path.join(out, f))
    stats = {}
    for d in keep:
        with open(os.path.join(out, d + ".json"), "w", encoding="utf-8") as fh:
            json.dump(days[d], fh, ensure_ascii=False, separators=(",", ":"))
        stats[d] = len(days[d])
    meta = {
        "generated": int(time.time()),
        "source": "epg.ovh (kodiwpigulce.pl)",
        "days": keep,
        "count": stats,
        "channels": [{"id": cid, "n": name, "g": grp, "l": logos.get(cid, "")} for cid, name, grp in CHANNELS],
    }
    with open(os.path.join(out, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, separators=(",", ":"))
    print("days:", stats, "channels with logo:", sum(1 for v in logos.values() if v))

if __name__ == "__main__":
    main()
